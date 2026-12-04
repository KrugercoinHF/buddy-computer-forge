import pytest
from fastapi.testclient import TestClient

import boardroom_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDROOM_DB_PATH", str(tmp_path / "boardroom.sqlite3"))
    monkeypatch.setenv("BOARDROOM_OWNER_TOKEN", "test-owner-token")
    with TestClient(boardroom_app.app) as test_client:
        yield test_client


def test_health_and_full_agent_directory(client):
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["agent_directory_size"] == 100
    assert health["external_models_connected"] is False
    agents = client.get("/api/agents").json()
    assert agents["total"] == 100
    assert len(agents["agents"]) == 100
    assert agents["agents"][0]["short_name"] == "CEO"


def test_boardroom_and_replay_pages_are_served(client):
    home = client.get("/")
    replay = client.get("/player")
    assert home.status_code == 200
    assert "AI Boardroom" in home.text
    assert replay.status_code == 200
    assert "Boardroom Replay" in replay.text
    assert "read-only" in replay.text.lower()


def test_meeting_simulation_creates_minutes_and_gated_proposals(client):
    created = client.post("/api/meetings", json={
        "topic": "Assess controlled beta readiness",
        "context": "Keep execution disabled and require owner approval.",
        "participant_count": 20,
    })
    assert created.status_code == 200
    meeting_id = created.json()["id"]
    result = client.post(f"/api/meetings/{meeting_id}/run")
    assert result.status_code == 200
    meeting = result.json()
    assert meeting["status"] == "completed"
    assert len(meeting["contributions"]) == 20
    assert meeting["minutes"]["key_themes"]
    assert len(meeting["proposals"]) == 3
    assert all(p["status"] == "pending_owner_approval" for p in meeting["proposals"])
    assert all(p["execution"] == "not_executed" for p in meeting["proposals"])


def test_owner_decision_is_required_and_never_executes(client):
    created = client.post("/api/meetings", json={"topic": "Review deployment readiness", "participant_count": 5}).json()
    meeting = client.post(f"/api/meetings/{created['id']}/run").json()
    proposal = meeting["proposals"][0]
    endpoint = f"/api/meetings/{created['id']}/proposals/{proposal['id']}/decision"
    payload = {"decision": "approve", "note": "Approved for planning only."}
    assert client.post(endpoint, json=payload).status_code == 401
    response = client.post(endpoint, json=payload, headers={"Authorization": "Bearer test-owner-token"})
    assert response.status_code == 200
    assert response.json()["proposal"]["status"] == "owner_approved"
    assert response.json()["proposal"]["execution"] == "not_executed"
    assert "No task" in response.json()["message"]


def test_invalid_agent_selection_is_rejected(client):
    response = client.post("/api/meetings", json={"topic": "Test invalid agent", "agent_ids": ["AG-999"]})
    assert response.status_code == 422


def test_dashboard_serves_the_interactive_boardroom_application(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Convene &amp; run meeting" in response.text or "Convene & run meeting" in response.text
    assert "function startMeeting" in response.text
    assert "/api/meetings" in response.text


def test_minutes_are_sha256_verifiable_and_p0_gate_passes(client):
    created = client.post("/api/meetings", json={
        "topic": "Verify evidence and safety gate", "participant_count": 5,
    }).json()
    meeting = client.post(f"/api/meetings/{created['id']}/run").json()
    assert meeting["safety_gate"]["id"] == "P0"
    assert meeting["safety_gate"]["status"] == "pass"
    assert all(item["passed"] for item in meeting["safety_gate"]["checks"])
    assert len(meeting["minutes_sha256"]) == 64
    verified = client.get(f"/api/meetings/{created['id']}/verify")
    assert verified.status_code == 200
    assert verified.json()["valid"] is True
    assert verified.json()["sha256"] == meeting["minutes_sha256"]


def _darkmatter_payload():
    from datetime import datetime, timezone
    rows = []
    for index in range(2):
        source = {
            "source_uri": f"https://research.example/source-{index}",
            "source_title": f"Research source {index}",
            "excerpt": f"Distinct captured research excerpt {index}.",
        }
        rows.append({
            "evidence_id": f"brave-evidence-{index}",
            **source,
            "source_hash": boardroom_app.canonical_sha256(source),
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "agent_profile_id": "research-agent-01",
            "confidence": 0.7,
        })
    return {
        "task_id": "darkmatter-live-task-001",
        "knowledge_record_id": "knowledge-record-001",
        "agent_profile_id": "research-agent-01",
        "term": "candidate cross-domain discovery",
        "confidence": 0.65,
        "evidence": rows,
        "specialist_synthesis": "Candidate synthesis with citations to brave-evidence-0 and brave-evidence-1.",
    }


def test_darkmatter_ingestion_requires_separate_service_token(client, monkeypatch):
    monkeypatch.setenv("BOARDROOM_DARKMATTER_INGESTION_TOKEN", "x" * 40)
    payload = _darkmatter_payload()
    assert client.post("/api/recommendations", json=payload).status_code == 401
    response = client.post(
        "/api/recommendations", json=payload,
        headers={"Authorization": "Bearer " + "x" * 40},
    )
    assert response.status_code == 201
    item = response.json()["recommendation"]
    assert client.get("/api/recommendations").status_code == 401
    assert client.get("/api/recommendations", headers={"Authorization": "Bearer test-owner-token"}).status_code == 200
    assert item["status"] == "pending_boardroom_review"
    assert item["execution"] == "not_executed"
    assert item["provider_deliberation"] is None
    assert len(item["evidence"]) == 2
    audit = client.get(
        f"/api/recommendations/{item['id']}/audit",
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert audit.status_code == 200
    assert audit.json()["events"][0]["event_type"] == "DARKMATTER_RECOMMENDATION_RECEIVED"


def test_darkmatter_ingestion_checks_provenance_and_task_idempotency(client, monkeypatch):
    monkeypatch.setenv("BOARDROOM_DARKMATTER_INGESTION_TOKEN", "x" * 40)
    headers = {"Authorization": "Bearer " + "x" * 40}
    payload = _darkmatter_payload()
    created = client.post("/api/recommendations", json=payload, headers=headers)
    assert created.status_code == 201
    duplicate = client.post("/api/recommendations", json=payload, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    changed = _darkmatter_payload()
    changed["term"] = "different discovery"
    conflict = client.post("/api/recommendations", json=changed, headers=headers)
    assert conflict.status_code == 409
    invalid = _darkmatter_payload()
    invalid["evidence"][0]["source_hash"] = "0" * 64
    rejected = client.post("/api/recommendations", json=invalid, headers=headers)
    assert rejected.status_code == 422


def test_live_boardroom_deliberation_is_owner_gated_and_never_executes(client, monkeypatch):
    monkeypatch.setenv("BOARDROOM_DARKMATTER_INGESTION_TOKEN", "x" * 40)
    payload = _darkmatter_payload()
    created = client.post(
        "/api/recommendations", json=payload,
        headers={"Authorization": "Bearer " + "x" * 40},
    ).json()["recommendation"]
    monkeypatch.setattr(boardroom_app, "provider_deliberate", lambda system, user: {
        "provider": "test-provider", "model": "test-model",
        "content": "Live provider response cites brave-evidence-0 and brave-evidence-1.",
        "usage": {"prompt_tokens": 300, "completion_tokens": 100},
        "tool_calls_disabled": True,
    })
    endpoint = f"/api/recommendations/{created['id']}/deliberate"
    assert client.post(endpoint).status_code == 401
    response = client.post(endpoint, headers={"Authorization": "Bearer test-owner-token"})
    assert response.status_code == 200
    item = response.json()["recommendation"]
    assert item["status"] == "awaiting_owner_decision"
    assert item["provider_deliberation"]["model"] == "test-model"
    assert len(item["provider_deliberation"]["sha256"]) == 64
    assert item["execution"] == "not_executed"
    assert client.post(endpoint, headers={"Authorization": "Bearer test-owner-token"}).status_code == 409
    decision_endpoint = f"/api/recommendations/{created['id']}/decision"
    assert client.post(decision_endpoint, json={"decision": "approve"}).status_code == 401
    decision = client.post(
        decision_endpoint, json={"decision": "approve", "note": "Owner review completed."},
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert decision.status_code == 200
    assert decision.json()["recommendation"]["status"] == "owner_approved"
    assert decision.json()["recommendation"]["execution"] == "not_executed"


def test_recommendations_dashboard_is_separate_from_simulation(client):
    response = client.get("/recommendations")
    assert response.status_code == 200
    assert "No simulated contributions" in response.text


def test_live_boardroom_provider_remains_disabled_without_explicit_opt_in(client, monkeypatch):
    monkeypatch.setenv("BOARDROOM_DARKMATTER_INGESTION_TOKEN", "x" * 40)
    monkeypatch.delenv("BOARDROOM_LIVE_PROVIDER", raising=False)
    monkeypatch.delenv("BOARDROOM_PROVIDER_API_KEY", raising=False)
    payload = _darkmatter_payload()
    item = client.post(
        "/api/recommendations", json=payload,
        headers={"Authorization": "Bearer " + "x" * 40},
    ).json()["recommendation"]
    response = client.post(
        f"/api/recommendations/{item['id']}/deliberate",
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert response.status_code == 503
    unchanged = client.get(
        f"/api/recommendations/{item['id']}",
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert unchanged.status_code == 200
    assert unchanged.json()["provider_deliberation"] is None
    assert unchanged.json()["status"] == "pending_boardroom_review"


def test_oversized_boardroom_evidence_is_rejected_before_provider_call(client, monkeypatch):
    monkeypatch.setenv("BOARDROOM_DARKMATTER_INGESTION_TOKEN", "x" * 40)
    payload = _darkmatter_payload()
    for index in range(3):
        source = {
            "source_uri": f"https://research.example/large-{index}",
            "source_title": f"Large source {index}",
            "excerpt": "evidence " * 900,
        }
        payload["evidence"].append({
            "evidence_id": f"large-evidence-{index}",
            **source,
            "source_hash": boardroom_app.canonical_sha256(source),
            "captured_at": payload["evidence"][0]["captured_at"],
            "agent_profile_id": "research-agent-01",
            "confidence": 0.6,
        })
    created = client.post(
        "/api/recommendations", json=payload,
        headers={"Authorization": "Bearer " + "x" * 40},
    )
    assert created.status_code == 201
    calls = []
    monkeypatch.setattr(boardroom_app, "provider_deliberate", lambda *args: calls.append(args))
    response = client.post(
        f"/api/recommendations/{created.json()['recommendation']['id']}/deliberate",
        headers={"Authorization": "Bearer test-owner-token"},
    )
    assert response.status_code == 413
    assert calls == []
