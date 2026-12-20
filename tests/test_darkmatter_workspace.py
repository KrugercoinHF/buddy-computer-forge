from fastapi.testclient import TestClient

from buddy import darkmatter_workspace as workspace


def test_health_reports_safe_capability_boundary():
    result = TestClient(workspace.app).get("/api/health")
    assert result.status_code == 200
    body = result.json()
    assert body["discovery_mode"] == "local_candidate_analysis"
    assert body["external_research_enabled"] is False
    assert body["agent_execution_enabled"] is False
    assert body["knowledge_writes_enabled"] is False


def test_discovery_returns_candidate_and_preserves_sources():
    client = TestClient(workspace.app)
    result = client.post("/api/discover", json={"evidence": [
        {"evidence_id": "one", "text": "Warrenvale hip hop community history",
         "source_uri": "https://example.org/one", "confidence": 0.9},
        {"evidence_id": "two", "text": "Warrenvale artists preserve hip hop culture",
         "source_uri": "https://example.org/two", "confidence": 0.8},
    ]})
    assert result.status_code == 200
    body = result.json()
    candidate = next(row for row in body["patterns"] if row["term"] == "warrenvale")
    assert candidate["status"] == "candidate_requires_human_review"
    assert candidate["source_uris"] == ["https://example.org/one", "https://example.org/two"]
    assert "not verified facts" in body["trust_notice"]


def test_discovery_rejects_non_http_source():
    result = TestClient(workspace.app).post("/api/discover", json={"evidence": [
        {"evidence_id": "one", "text": "some evidence", "source_uri": "file:///tmp/private"}
    ]})
    assert result.status_code == 422


def test_integrations_are_not_configured_without_environment(monkeypatch):
    for key in ("BUDDY_ECO_API_URL", "BUDDY_ECO_API_TOKEN",
                "BUDDY_BOARDROOM_API_URL", "BUDDY_BOARDROOM_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    result = TestClient(workspace.app).get("/api/integrations")
    assert result.status_code == 200
    body = result.json()
    assert body["buddyeco"]["status"] == "not_configured"
    assert body["boardroom"]["status"] == "not_configured"


def test_integration_adapter_uses_read_only_endpoints(monkeypatch):
    monkeypatch.setenv("BUDDY_ECO_API_URL", "https://eco.example")
    monkeypatch.setenv("BUDDY_ECO_API_TOKEN", "test-token")
    monkeypatch.setenv("BUDDY_BOARDROOM_API_URL", "https://boardroom.example")
    calls = []

    def fake_get(base, path, token=""):
        calls.append((base, path, token))
        if path == "/api/health":
            return {"provider_mode": "simulation_only", "external_models_connected": False}
        if path == "/api/agents?limit=100":
            return {"total": 100, "agents": []}
        if path == "/v1/agents?limit=100":
            return {"total": 12, "agents": []}
        if path == "/v1/knowledge/records?limit=100":
            return {"records": [{"status": "PENDING_REVIEW"}]}
        if path == "/v1/knowledge/audit?limit=100":
            return {"events": [{"id": "event-1"}]}
        if path == "/v1/approvals?limit=1":
            return {"items": []}
        raise AssertionError(f"Unexpected endpoint: {path}")

    monkeypatch.setattr(workspace, "_get_json", fake_get)
    body = TestClient(workspace.app).get("/api/integrations").json()
    assert body["buddyeco"]["knowledge_records"] == 1
    assert body["buddyeco"]["pending_review"] is None
    assert body["buddyeco"]["agents"] == 12
    assert body["buddyeco"]["audit_events"] == 1
    assert body["boardroom"]["agents"] == 100
    assert body["boardroom"]["provider_mode"] == "simulation_only"
    assert all(path.startswith("/api/") or path.startswith("/v1/") for _, path, _ in calls)
    assert all(method not in {"POST", "PUT", "PATCH", "DELETE"} for method in [])


def test_research_routes_require_control_token(monkeypatch):
    monkeypatch.delenv("BUDDY_DARKMATTER_CONTROL_TOKEN", raising=False)
    client = TestClient(workspace.app)
    result = client.post("/api/research/plan", json={
        "task_id": "task-1",
        "agent_profile_id": "research-agent-01",
        "queries": ["bounded research query"],
    })
    assert result.status_code == 503


def test_research_status_exposes_limits_without_claiming_live_verification(monkeypatch):
    monkeypatch.setenv("BUDDY_ECO_AGENT_TOKEN", "agent-token")
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "search-token")
    body = TestClient(workspace.app).get("/api/research/status").json()
    assert body["limits"]["queries_per_task"] == 3
    assert body["limits"]["results_per_query"] == 5
    assert body["limits"]["automatic_retries"] == 0
    assert body["live_provider_verified"] is False
