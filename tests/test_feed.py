"""Tests for feed endpoints (polling and SSE)."""
import time

from app.main import store
from app.models.domain import Observation


def _create_test_observation(
    obs_id: str = "test-obs-1",
    receiver_id: str = "RX-01",
    timestamp: str = "2026-03-07T10:00:00+00:00",
) -> Observation:
    return Observation(
        observation_id=obs_id,
        timestamp=timestamp,
        receiver_id=receiver_id,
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


class TestPollingEndpoint:
    def test_get_observations_empty(self, client, team_headers):
        resp = client.get(
            "/feed/observations", headers=team_headers
        )
        assert resp.status_code == 200
        assert resp.json()["count"] == 0
        assert resp.json()["observations"] == []

    def test_get_observations_returns_data(
        self, client, team_headers
    ):
        obs = _create_test_observation()
        store.add_observation(obs)

        resp = client.get(
            "/feed/observations", headers=team_headers
        )
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        data = resp.json()["observations"][0]
        assert data["observation_id"] == "test-obs-1"
        assert data["receiver_id"] == "RX-01"
        assert data["rssi_dbm"] == -65.0
        assert len(data["iq_snapshot"]) == 256

    def test_observations_exclude_ground_truth(
        self, client, team_headers
    ):
        obs = _create_test_observation()
        store.add_observation(obs)

        resp = client.get(
            "/feed/observations", headers=team_headers
        )
        data = resp.json()["observations"][0]
        # Verify no ground truth fields
        assert "_emitter_id" not in data
        assert "_true_signal_type" not in data
        assert "_true_modulation" not in data
        assert "_true_affiliation" not in data
        assert "_true_position_lat" not in data
        assert "_true_position_lon" not in data
        assert "emitter_id" not in data
        assert "true_signal_type" not in data

    def test_since_filter(self, client, team_headers):
        obs1 = _create_test_observation(
            "obs-1", timestamp="2026-03-07T10:00:00+00:00"
        )
        obs2 = _create_test_observation(
            "obs-2", timestamp="2026-03-07T10:01:00+00:00"
        )
        store.add_observation(obs1)
        store.add_observation(obs2)

        resp = client.get(
            "/feed/observations?since=2026-03-07T10:00:30%2B00:00",
            headers=team_headers,
        )
        assert resp.json()["count"] == 1
        assert (
            resp.json()["observations"][0]["observation_id"] == "obs-2"
        )

    def test_limit_parameter(self, client, team_headers):
        for i in range(10):
            obs = _create_test_observation(
                f"obs-{i}",
                timestamp=f"2026-03-07T10:00:{i:02d}+00:00",
            )
            store.add_observation(obs)

        resp = client.get(
            "/feed/observations?limit=3", headers=team_headers
        )
        assert resp.json()["count"] == 3
        assert resp.json()["has_more"] is True

    def test_receiver_id_filter(self, client, team_headers):
        obs1 = _create_test_observation("obs-rx1", receiver_id="RX-01")
        obs2 = _create_test_observation("obs-rx2", receiver_id="RX-02")
        store.add_observation(obs1)
        store.add_observation(obs2)

        resp = client.get(
            "/feed/observations?receiver_id=RX-01",
            headers=team_headers,
        )
        assert resp.json()["count"] == 1
        assert (
            resp.json()["observations"][0]["receiver_id"] == "RX-01"
        )

    def test_limit_validation(self, client, team_headers):
        resp = client.get(
            "/feed/observations?limit=0", headers=team_headers
        )
        assert resp.status_code == 422

        resp = client.get(
            "/feed/observations?limit=501", headers=team_headers
        )
        assert resp.status_code == 422

    def test_requires_auth(self, client):
        resp = client.get("/feed/observations")
        assert resp.status_code == 401
