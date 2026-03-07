"""Tests for security measures."""
from app.main import store
from app.models.domain import Observation


def _add_obs(obs_id: str) -> None:
    store.add_observation(
        Observation(
            observation_id=obs_id,
            timestamp="2026-03-07T10:00:00+00:00",
            receiver_id="RX-01",
            rssi_dbm=-65.0,
            iq_snapshot=[0.1] * 256,
            snr_estimate_db=15.0,
            time_of_arrival_ns=1000.0,
            _emitter_id="EM-F01",
            _true_signal_type="Radar-Altimeter",
            _true_modulation="fmcw",
            _true_affiliation="friendly",
            _true_position_lat=49.263,
            _true_position_lon=-123.247,
        )
    )


class TestGroundTruthLeakage:
    def test_feed_observations_no_ground_truth(
        self, client, team_headers
    ):
        _add_obs("sec-obs-1")
        resp = client.get(
            "/feed/observations", headers=team_headers
        )
        data = resp.json()["observations"][0]
        # Check no ground truth in response
        all_keys = set(data.keys())
        forbidden_keys = {
            "_emitter_id",
            "_true_signal_type",
            "_true_modulation",
            "_true_affiliation",
            "_true_position_lat",
            "_true_position_lon",
            "emitter_id",
            "true_signal_type",
            "true_modulation",
            "true_affiliation",
            "true_position_lat",
            "true_position_lon",
        }
        assert all_keys.isdisjoint(forbidden_keys)

    def test_ground_truth_only_via_admin(
        self, client, team_headers, admin_headers
    ):
        _add_obs("sec-obs-2")

        # Team cannot access
        resp = client.get(
            "/admin/ground-truth", headers=team_headers
        )
        assert resp.status_code == 403

        # Admin can access and sees ground truth
        resp = client.get(
            "/admin/ground-truth", headers=admin_headers
        )
        assert resp.status_code == 200
        if resp.json()["count"] > 0:
            entry = resp.json()["entries"][0]
            assert "true_signal_type" in entry
            assert "emitter_id" in entry


class TestCrossTeamIsolation:
    def test_team_cannot_see_other_team_scores_detail(
        self, client, admin_headers
    ):
        # Register two teams
        resp1 = client.post(
            "/admin/teams",
            json={"team_name": "Isolated A"},
            headers=admin_headers,
        )
        key_a = resp1.json()["api_key"]

        resp2 = client.post(
            "/admin/teams",
            json={"team_name": "Isolated B"},
            headers=admin_headers,
        )
        key_b = resp2.json()["api_key"]

        # Team A submits
        _add_obs("iso-1")
        client.post(
            "/submissions/classify",
            json={
                "observation_id": "iso-1",
                "classification_label": "Radar-Altimeter",
                "confidence": 0.9,
            },
            headers={"X-API-Key": key_a},
        )

        # Team B checks scores/me - should see own empty scores
        resp = client.get(
            "/scores/me", headers={"X-API-Key": key_b}
        )
        assert resp.status_code == 200
        assert resp.json()["submissions_count"] == 0

        # Team A checks scores/me - should see own submission
        resp = client.get(
            "/scores/me", headers={"X-API-Key": key_a}
        )
        assert resp.status_code == 200
        assert resp.json()["submissions_count"] == 1

class TestInputValidation:
    def test_sql_injection_in_team_name(
        self, client, admin_headers
    ):
        resp = client.post(
            "/admin/teams",
            json={"team_name": "'; DROP TABLE teams; --"},
            headers=admin_headers,
        )
        # Should be rejected by regex pattern validator
        assert resp.status_code == 422

    def test_xss_in_classification_label(
        self, client, team_headers
    ):
        _add_obs("xss-1")
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "xss-1",
                "classification_label": "<script>alert(1)</script>",
                "confidence": 0.5,
            },
            headers=team_headers,
        )
        # This should still be accepted (label is stored as string,
        # never rendered as HTML) but won't match any signal type
        assert resp.status_code == 200

    def test_very_long_observation_id_rejected(
        self, client, team_headers
    ):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "x" * 65,
                "classification_label": "test",
                "confidence": 0.5,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_very_long_classification_label_rejected(
        self, client, team_headers
    ):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "x" * 101,
                "confidence": 0.5,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422


class TestRequestSizeLimit:
    def test_large_request_rejected(self, client, team_headers):
        # Create a payload larger than 1MB
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "test",
                "confidence": 0.5,
                "extra_field": "x" * 2_000_000,
            },
            headers={
                **team_headers,
                "Content-Length": "2000000",
            },
        )
        # Should be rejected by middleware (413) or by Pydantic (422)
        assert resp.status_code in (413, 422)


class TestCORS:
    def test_cors_headers_present(self, client):
        resp = client.options(
            "/health",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.status_code == 200
        assert "access-control-allow-origin" in resp.headers
