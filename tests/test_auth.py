"""Tests for authentication system."""


class TestTeamAuth:
    def test_missing_api_key_returns_401(self, client):
        resp = client.get("/config/receivers")
        assert resp.status_code == 401
        assert "Missing" in resp.json()["detail"]

    def test_invalid_api_key_returns_403(self, client):
        resp = client.get(
            "/config/receivers",
            headers={"X-API-Key": "invalid-key-12345"},
        )
        assert resp.status_code == 403
        assert "Invalid" in resp.json()["detail"]

    def test_valid_team_key_grants_access(self, client, team_headers):
        resp = client.get("/config/receivers", headers=team_headers)
        assert resp.status_code == 200

    def test_team_key_cannot_access_admin(self, client, team_headers):
        resp = client.get("/admin/teams", headers=team_headers)
        assert resp.status_code == 403

    def test_team_key_cannot_start_simulation(self, client, team_headers):
        resp = client.post(
            "/admin/simulation/start", headers=team_headers
        )
        assert resp.status_code == 403

    def test_team_key_cannot_register_teams(self, client, team_headers):
        resp = client.post(
            "/admin/teams",
            json={"team_name": "Sneaky"},
            headers=team_headers,
        )
        assert resp.status_code == 403

    def test_team_key_cannot_get_ground_truth(self, client, team_headers):
        resp = client.get(
            "/admin/ground-truth", headers=team_headers
        )
        assert resp.status_code == 403


class TestAdminAuth:
    def test_missing_admin_key_returns_401(self, client):
        resp = client.get("/admin/teams")
        assert resp.status_code == 401

    def test_invalid_admin_key_returns_403(self, client):
        resp = client.get(
            "/admin/teams",
            headers={"X-API-Key": "wrong-admin-key"},
        )
        assert resp.status_code == 403

    def test_valid_admin_key_grants_access(self, client, admin_headers):
        resp = client.get("/admin/teams", headers=admin_headers)
        assert resp.status_code == 200


class TestHealthPublicAccess:
    def test_health_no_auth_required(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
