from fastapi.testclient import TestClient

from buddy.ui_app import app


def test_buddyview_dashboard_is_served_with_security_headers():
    with TestClient(app) as client:
        response = client.get("/buddyview")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_buddyview_dashboard_labels_all_telemetry_as_simulated():
    with TestClient(app) as client:
        response = client.get("/buddyview")

    assert "SIMULATED DATA" in response.text
    lowered = response.text.lower()
    assert "simulation mode" in lowered
    assert "synthetic telemetry" in lowered
    assert "no people are detected" in lowered
    assert "VIRTUAL NODES" in response.text


def test_buddyview_health_is_public_and_fail_closed():
    with TestClient(app) as client:
        response = client.get("/api/buddyview/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "ok",
        "forge_api": True,
        "mode": "simulation",
        "hardware_connected": False,
        "human_detection_enabled": False,
        "vital_signs_enabled": False,
        "writes_enabled": False,
    }


def test_buddyview_does_not_embed_owner_credentials_or_call_privileged_api():
    with TestClient(app) as client:
        html = client.get("/buddyview").text

    assert "BUDDY_OWNER_TOKEN" not in html
    assert "Authorization" not in html
    assert "/api/overview" not in html
    assert "/api/nodes" not in html
