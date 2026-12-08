import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bot_departments.api import router

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-token")
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)

def test_agency_provider_status_requires_owner_authentication(client):
    response = client.get("/api/bot-departments/agency/providers")
    assert response.status_code == 401

def test_agency_provider_status_rejects_invalid_owner_token(client):
    response = client.get(
        "/api/bot-departments/agency/providers",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401

def test_agency_provider_status_accepts_owner_token(client):
    response = client.get(
        "/api/bot-departments/agency/providers",
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert response.status_code == 200
    assert response.json()["live_inference_enabled"] is False

def test_agency_intake_requires_owner_token_and_returns_advisory_plan(client):
    response = client.post(
        "/api/bot-departments/agency/intake",
        json={"process": "Monthly payroll review", "service": "payroll"},
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "workflow_planned"
    assert body["coordinator"] == "AutoGenius"
    assert body["workflow_tracking"]["workflow_id"]
    assert body["permission_policy"]["execution_enabled"] is False
    assert body["permission_policy"]["execution_enabled"] is False
