import os

from fastapi.testclient import TestClient

from buddy.ui_app import app


def test_publishing_studio_is_served_with_private_security_headers():
    with TestClient(app) as client:
        response = client.get("/publishing")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "PRIVATE WORKSPACE" in response.text
    assert "Publication controls are intentionally disabled" in response.text


def test_first_project_requires_owner_authentication(monkeypatch):
    monkeypatch.delenv("BUDDY_OWNER_TOKEN", raising=False)
    with TestClient(app) as client:
        response = client.get("/api/publishing/first-project")
    assert response.status_code == 503


def test_first_project_returns_private_original_editorial_and_release_lock(monkeypatch):
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-secret")
    with TestClient(app) as client:
        response = client.get(
            "/api/publishing/first-project",
            headers={"Authorization": "Bearer test-owner-secret"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "hfnc-issue-001"
    assert data["status"] == "private_draft"
    assert data["publication_locked"] is True
    assert data["owner_release_command_required"] is True
    assert "Hoodfellaz NC" in data["editorial"]["article"]
    assert "Rickeano" in data["editorial"]["article"]
    assert data["production"]["photo_policy"].startswith("Use real")
    assert data["business_model"]["integrations"].startswith("No store")


def test_no_publication_or_store_mutation_routes_exist():
    routes = {route.path for route in app.routes}
    assert "/api/publishing/first-project" in routes
    assert "/api/publishing/publish" not in routes
    assert "/api/publishing/store" not in routes
    assert "/api/publishing/send" not in routes
