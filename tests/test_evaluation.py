"""Tests for the evaluation system."""

import time

import pytest

from app.main import store


class TestEvalObservations:
    def test_get_eval_observations(self, client, team_headers):
        resp = client.get("/evaluate/observations", headers=team_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "observations" in data
        assert "count" in data
        assert data["count"] > 0
        assert data["count"] == len(data["observations"])

    def test_eval_observations_no_ground_truth(self, client, team_headers):
        """Eval observations must NOT leak ground truth."""
        resp = client.get("/evaluate/observations", headers=team_headers)
        data = resp.json()
        for obs in data["observations"]:
            assert "_true_signal_type" not in obs
            assert "_true_affiliation" not in obs
            assert "_true_modulation" not in obs
            assert "_emitter_id" not in obs
            assert "_true_position_lat" not in obs
            assert "_true_position_lon" not in obs

    def test_eval_observations_require_auth(self, client):
        resp = client.get("/evaluate/observations")
        assert resp.status_code == 401

    def test_eval_observations_same_for_all_teams(
        self, client, team_headers, second_team_key
    ):
        """Every team must get the same eval observations."""
        resp1 = client.get("/evaluate/observations", headers=team_headers)
        resp2 = client.get(
            "/evaluate/observations",
            headers={"X-API-Key": second_team_key},
        )
        obs1 = resp1.json()["observations"]
        obs2 = resp2.json()["observations"]
        assert len(obs1) == len(obs2)
        for o1, o2 in zip(obs1, obs2):
            assert o1["observation_id"] == o2["observation_id"]
            assert o1["iq_snapshot"] == o2["iq_snapshot"]

    def test_eval_observations_have_valid_fields(
        self, client, team_headers
    ):
        resp = client.get("/evaluate/observations", headers=team_headers)
        data = resp.json()
        for obs in data["observations"]:
            assert isinstance(obs["observation_id"], str)
            assert isinstance(obs["rssi_dbm"], float)
            assert isinstance(obs["iq_snapshot"], list)
            assert len(obs["iq_snapshot"]) == 256
            assert isinstance(obs["snr_estimate_db"], float)
            assert obs["receiver_id"].startswith("RX-")


class TestEvalSubmit:
    def _get_eval_obs(self, client, headers):
        resp = client.get("/evaluate/observations", headers=headers)
        return resp.json()["observations"]

    def test_submit_all_observations(self, client, team_headers):
        """Submit for all eval obs and get a score back."""
        obs_list = self._get_eval_obs(client, team_headers)
        submissions = [
            {
                "observation_id": obs["observation_id"],
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
            }
            for obs in obs_list
        ]
        resp = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={"submissions": submissions},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "total_score" in data
        assert "classification_score" in data
        assert "geolocation_score" in data
        assert "novelty_detection_score" in data
        assert data["total_observations"] == len(obs_list)
        assert data["submissions_count"] == len(obs_list)
        assert data["coverage"] == 100.0
        assert data["attempt_number"] == 1
        assert data["is_best"] is True
        assert data["cooldown_seconds"] == 60

    def test_submit_partial_coverage(self, client, team_headers):
        """Submit for only some observations."""
        obs_list = self._get_eval_obs(client, team_headers)
        half = obs_list[: len(obs_list) // 2]
        submissions = [
            {
                "observation_id": obs["observation_id"],
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
            }
            for obs in half
        ]
        resp = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={"submissions": submissions},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["submissions_count"] == len(half)
        assert data["coverage"] < 100.0

    def test_submit_invalid_observation_id(self, client, team_headers):
        resp = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={
                "submissions": [
                    {
                        "observation_id": "fake-id-not-in-eval",
                        "classification_label": "test",
                        "confidence": 0.5,
                    }
                ]
            },
        )
        assert resp.status_code == 400
        assert "Unknown eval observation_id" in resp.json()["detail"]

    def test_submit_duplicate_observation_ids(self, client, team_headers):
        obs_list = self._get_eval_obs(client, team_headers)
        obs_id = obs_list[0]["observation_id"]
        resp = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={
                "submissions": [
                    {
                        "observation_id": obs_id,
                        "classification_label": "test",
                        "confidence": 0.5,
                    },
                    {
                        "observation_id": obs_id,
                        "classification_label": "test2",
                        "confidence": 0.5,
                    },
                ]
            },
        )
        assert resp.status_code == 400
        assert "Duplicate" in resp.json()["detail"]

    def test_submit_requires_auth(self, client):
        resp = client.post(
            "/evaluate/submit",
            json={
                "submissions": [
                    {
                        "observation_id": "x",
                        "classification_label": "test",
                        "confidence": 0.5,
                    }
                ]
            },
        )
        assert resp.status_code == 401

    def test_cooldown_enforced(self, client, team_headers):
        """Second attempt within cooldown should be rejected."""
        obs_list = self._get_eval_obs(client, team_headers)
        submissions = [
            {
                "observation_id": obs_list[0]["observation_id"],
                "classification_label": "test",
                "confidence": 0.5,
            }
        ]
        # First attempt
        resp1 = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={"submissions": submissions},
        )
        assert resp1.status_code == 200

        # Second attempt immediately — should be rate limited
        resp2 = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={"submissions": submissions},
        )
        assert resp2.status_code == 429
        assert "Cooldown" in resp2.json()["detail"]

    def test_best_score_tracked(self, client, team_api_key, admin_key):
        """Best score should be tracked across attempts."""
        headers = {"X-API-Key": team_api_key}
        obs_list = self._get_eval_obs(client, headers)

        # First attempt: submit for just one observation
        resp1 = client.post(
            "/evaluate/submit",
            headers=headers,
            json={
                "submissions": [
                    {
                        "observation_id": obs_list[0]["observation_id"],
                        "classification_label": "Radar-Altimeter",
                        "confidence": 0.5,
                    }
                ]
            },
        )
        assert resp1.status_code == 200
        score1 = resp1.json()["total_score"]
        assert resp1.json()["is_best"] is True
        assert resp1.json()["attempt_number"] == 1

        # Reset cooldown by manipulating internal state
        team = store.get_team_by_api_key(team_api_key)
        with store._lock:
            store._eval_last_attempt[team.team_id] = 0.0

        # Second attempt: submit for all observations
        submissions = [
            {
                "observation_id": obs["observation_id"],
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
            }
            for obs in obs_list
        ]
        resp2 = client.post(
            "/evaluate/submit",
            headers=headers,
            json={"submissions": submissions},
        )
        assert resp2.status_code == 200
        assert resp2.json()["attempt_number"] == 2
        # More coverage should give higher or equal score
        assert resp2.json()["best_total_score"] >= score1

    def test_submit_with_geolocation(self, client, team_headers):
        """Submissions with lat/lon should affect geolocation score."""
        obs_list = self._get_eval_obs(client, team_headers)
        submissions = [
            {
                "observation_id": obs["observation_id"],
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
                "estimated_latitude": 49.2620,
                "estimated_longitude": -123.2500,
            }
            for obs in obs_list
        ]
        resp = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={"submissions": submissions},
        )
        assert resp.status_code == 200
        data = resp.json()
        # With geo estimates, geo score should be > 0
        assert data["geolocation_score"] > 0
        assert data["average_cep_meters"] is not None

    def test_empty_submissions_rejected(self, client, team_headers):
        resp = client.post(
            "/evaluate/submit",
            headers=team_headers,
            json={"submissions": []},
        )
        assert resp.status_code == 422


class TestEvalScoring:
    def test_missing_obs_penalized(self, client, team_api_key, admin_key):
        """Submitting for fewer obs should give lower score than full coverage."""
        headers = {"X-API-Key": team_api_key}
        obs_list = client.get(
            "/evaluate/observations", headers=headers
        ).json()["observations"]

        # Full coverage
        full_subs = [
            {
                "observation_id": obs["observation_id"],
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
            }
            for obs in obs_list
        ]
        resp_full = client.post(
            "/evaluate/submit",
            headers=headers,
            json={"submissions": full_subs},
        )
        full_score = resp_full.json()["total_score"]

        # Reset cooldown
        team = store.get_team_by_api_key(team_api_key)
        with store._lock:
            store._eval_last_attempt[team.team_id] = 0.0

        # Partial coverage (just 1 observation)
        partial_subs = [
            {
                "observation_id": obs_list[0]["observation_id"],
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
            }
        ]
        resp_partial = client.post(
            "/evaluate/submit",
            headers=headers,
            json={"submissions": partial_subs},
        )
        partial_score = resp_partial.json()["total_score"]

        assert full_score > partial_score
