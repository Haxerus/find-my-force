"""Tests for submission endpoints."""
from app.main import store
from app.models.domain import Observation


def _add_test_observation(obs_id: str = "test-obs-1") -> None:
    obs = Observation(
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
        _true_position_lat=49.2630,
        _true_position_lon=-123.2470,
    )
    store.add_observation(obs)


class TestSingleSubmission:
    def test_submit_valid_classification(
        self, client, team_headers
    ):
        _add_test_observation()
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "test-obs-1",
                "classification_label": "Radar-Altimeter",
                "confidence": 0.95,
            },
            headers=team_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["accepted"] is True
        assert data["message"] == "accepted"
        assert data["observation_id"] == "test-obs-1"

    def test_submit_with_position(self, client, team_headers):
        _add_test_observation()
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "test-obs-1",
                "classification_label": "Radar-Altimeter",
                "confidence": 0.9,
                "estimated_latitude": 49.263,
                "estimated_longitude": -123.247,
            },
            headers=team_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["accepted"] is True

    def test_submit_nonexistent_observation(
        self, client, team_headers
    ):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "does-not-exist",
                "classification_label": "Radar-Altimeter",
                "confidence": 0.5,
            },
            headers=team_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["accepted"] is False
        assert resp.json()["message"] == "observation_not_found"

    def test_submit_duplicate_rejected(self, client, team_headers):
        _add_test_observation()
        body = {
            "observation_id": "test-obs-1",
            "classification_label": "Radar-Altimeter",
            "confidence": 0.9,
        }
        resp1 = client.post(
            "/submissions/classify",
            json=body,
            headers=team_headers,
        )
        assert resp1.json()["accepted"] is True

        resp2 = client.post(
            "/submissions/classify",
            json=body,
            headers=team_headers,
        )
        assert resp2.json()["accepted"] is False
        assert resp2.json()["message"] == "duplicate"

    def test_invalid_confidence_too_high(
        self, client, team_headers
    ):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "test",
                "confidence": 1.5,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_invalid_confidence_negative(
        self, client, team_headers
    ):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "test",
                "confidence": -0.1,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_invalid_latitude(self, client, team_headers):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "test",
                "confidence": 0.5,
                "estimated_latitude": 91.0,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_invalid_longitude(self, client, team_headers):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "test",
                "confidence": 0.5,
                "estimated_longitude": 181.0,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_empty_classification_label(self, client, team_headers):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "",
                "confidence": 0.5,
            },
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_requires_auth(self, client):
        resp = client.post(
            "/submissions/classify",
            json={
                "observation_id": "obs-1",
                "classification_label": "test",
                "confidence": 0.5,
            },
        )
        assert resp.status_code == 401


class TestBatchSubmission:
    def test_batch_valid(self, client, team_headers):
        _add_test_observation("batch-obs-1")
        _add_test_observation("batch-obs-2")

        resp = client.post(
            "/submissions/batch",
            json={
                "submissions": [
                    {
                        "observation_id": "batch-obs-1",
                        "classification_label": "Radar-Altimeter",
                        "confidence": 0.9,
                    },
                    {
                        "observation_id": "batch-obs-2",
                        "classification_label": "Satcom",
                        "confidence": 0.8,
                    },
                ]
            },
            headers=team_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["accepted_count"] == 2
        assert data["rejected_count"] == 0

    def test_batch_mixed_valid_invalid(self, client, team_headers):
        _add_test_observation("batch-mix-1")

        resp = client.post(
            "/submissions/batch",
            json={
                "submissions": [
                    {
                        "observation_id": "batch-mix-1",
                        "classification_label": "Radar-Altimeter",
                        "confidence": 0.9,
                    },
                    {
                        "observation_id": "nonexistent",
                        "classification_label": "Satcom",
                        "confidence": 0.8,
                    },
                ]
            },
            headers=team_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["accepted_count"] == 1
        assert data["rejected_count"] == 1

    def test_batch_empty_rejected(self, client, team_headers):
        resp = client.post(
            "/submissions/batch",
            json={"submissions": []},
            headers=team_headers,
        )
        assert resp.status_code == 422

    def test_batch_over_limit_rejected(self, client, team_headers):
        submissions = [
            {
                "observation_id": f"obs-{i}",
                "classification_label": "test",
                "confidence": 0.5,
            }
            for i in range(101)
        ]
        resp = client.post(
            "/submissions/batch",
            json={"submissions": submissions},
            headers=team_headers,
        )
        assert resp.status_code == 422
