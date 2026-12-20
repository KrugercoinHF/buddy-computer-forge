from fastapi.testclient import TestClient

from buddy import db, main
from buddy.main import app


def setup_container_test(monkeypatch, tmp_path, enabled):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "container-boundary-test.db")
    monkeypatch.setattr(main, "WORKSPACE_ROOT", tmp_path / "workspace")
    monkeypatch.setattr(main, "ENABLE_CONTAINERS", enabled)
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-token")


def owner_headers():
    return {"Authorization": "Bearer test-owner-token"}


def test_container_execution_disabled_fails_closed(monkeypatch, tmp_path):
    setup_container_test(monkeypatch, tmp_path, enabled=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/tasks/execute",
            headers=owner_headers(),
            json={"type": "container_python", "submitted_code": "print('hello')"},
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "container execution is disabled"

        health = client.get("/api/health").json()
        assert health["features"]["container_execution"] is False
        assert health["features"]["container_execution_configured"] is False

        capabilities = client.get("/api/capabilities", headers=owner_headers()).json()
        assert capabilities["container_execution_enabled"] is False
        assert capabilities["container_execution_configured"] is False


def test_enabled_container_config_does_not_claim_or_run_execution(monkeypatch, tmp_path):
    setup_container_test(monkeypatch, tmp_path, enabled=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/tasks/execute",
            headers=owner_headers(),
            json={"type": "container_python", "submitted_code": "print('hello')"},
        )
        assert response.status_code == 501
        assert response.json()["detail"] == "container execution is not implemented"

        health = client.get("/api/health").json()
        assert health["features"]["container_execution"] is False
        assert health["features"]["container_execution_configured"] is True

        capabilities = client.get("/api/capabilities", headers=owner_headers()).json()
        assert capabilities["container_execution_enabled"] is False
        assert capabilities["container_execution_configured"] is True
