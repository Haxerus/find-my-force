"""Tests for admin endpoints."""


class TestTeamManagement:
    def test_register_team(self, client, admin_headers):
        resp = client.post(
            "/admin/teams",
            json={"team_name": "Alpha Squad"},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["team_name"] == "Alpha Squad"
        assert len(data["api_key"]) > 20
        assert data["team_id"]

    def test_register_team_invalid_name(self, client, admin_headers):
        resp = client.post(
            "/admin/teams",
            json={"team_name": "Bad<script>Name"},
            headers=admin_headers,
        )
        assert resp.status_code == 422

    def test_register_team_empty_name(self, client, admin_headers):
        resp = client.post(
            "/admin/teams",
            json={"team_name": ""},
            headers=admin_headers,
        )
        assert resp.status_code == 422

    def test_list_teams(self, client, admin_headers):
        # Register two teams
        client.post(
            "/admin/teams",
            json={"team_name": "Team A"},
            headers=admin_headers,
        )
        client.post(
            "/admin/teams",
            json={"team_name": "Team B"},
            headers=admin_headers,
        )
        resp = client.get("/admin/teams", headers=admin_headers)
        assert resp.status_code == 200
        assert len(resp.json()["teams"]) == 2

    def test_delete_team(self, client, admin_headers):
        resp = client.post(
            "/admin/teams",
            json={"team_name": "To Delete"},
            headers=admin_headers,
        )
        team_id = resp.json()["team_id"]

        resp = client.delete(
            f"/admin/teams/{team_id}", headers=admin_headers
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"

        # Verify deleted
        resp = client.get("/admin/teams", headers=admin_headers)
        assert len(resp.json()["teams"]) == 0

    def test_delete_nonexistent_team(self, client, admin_headers):
        resp = client.delete(
            "/admin/teams/nonexistent-id", headers=admin_headers
        )
        assert resp.status_code == 404

    def test_deleted_team_key_no_longer_works(
        self, client, admin_headers
    ):
        resp = client.post(
            "/admin/teams",
            json={"team_name": "Temp Team"},
            headers=admin_headers,
        )
        team_id = resp.json()["team_id"]
        api_key = resp.json()["api_key"]

        # Works before delete
        resp = client.get(
            "/config/receivers", headers={"X-API-Key": api_key}
        )
        assert resp.status_code == 200

        # Delete
        client.delete(
            f"/admin/teams/{team_id}", headers=admin_headers
        )

        # No longer works
        resp = client.get(
            "/config/receivers", headers={"X-API-Key": api_key}
        )
        assert resp.status_code == 403


class TestSimulationControl:
    def test_simulation_status_default_stopped(
        self, client, admin_headers
    ):
        resp = client.get(
            "/admin/simulation/status", headers=admin_headers
        )
        assert resp.status_code == 200
        assert resp.json()["state"] == "stopped"

    def test_start_simulation(self, client, admin_headers):
        resp = client.post(
            "/admin/simulation/start", headers=admin_headers
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "started"

        # Verify running
        resp = client.get(
            "/admin/simulation/status", headers=admin_headers
        )
        assert resp.json()["state"] == "running"

        # Stop it
        client.post(
            "/admin/simulation/stop", headers=admin_headers
        )

    def test_stop_simulation(self, client, admin_headers):
        client.post(
            "/admin/simulation/start", headers=admin_headers
        )
        resp = client.post(
            "/admin/simulation/stop", headers=admin_headers
        )
        assert resp.status_code == 200

        resp = client.get(
            "/admin/simulation/status", headers=admin_headers
        )
        assert resp.json()["state"] == "stopped"

    def test_reset_simulation(self, client, admin_headers):
        client.post(
            "/admin/simulation/start", headers=admin_headers
        )
        resp = client.post(
            "/admin/simulation/reset", headers=admin_headers
        )
        assert resp.status_code == 200

        resp = client.get(
            "/admin/simulation/status", headers=admin_headers
        )
        assert resp.json()["state"] == "stopped"
        assert resp.json()["tick_count"] == 0


class TestGroundTruth:
    def test_ground_truth_empty_initially(
        self, client, admin_headers
    ):
        resp = client.get(
            "/admin/ground-truth", headers=admin_headers
        )
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

    def test_admin_scores_empty_initially(
        self, client, admin_headers
    ):
        resp = client.get(
            "/admin/scores", headers=admin_headers
        )
        assert resp.status_code == 200
        assert resp.json()["scores"] == []
