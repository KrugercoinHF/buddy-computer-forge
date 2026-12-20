from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from buddy import db, main
from buddy.main import app


def setup_security(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "retry-test.db")
    monkeypatch.setattr(main, "WORKSPACE_ROOT", tmp_path / "workspace")
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-token")


def headers(node):
    return {"X-Buddy-Node": node["node_id"], "X-Buddy-Node-Token": node["node_token"]}


def enroll(client, node_id):
    enrollment = client.post(
        "/api/nodes/enrollments",
        headers={"Authorization": "Bearer test-owner-token"},
        json={"node_id": node_id, "name": node_id, "ttl_minutes": 15},
    ).json()
    return client.post("/api/nodes/enroll", json={
        "enrollment_code": enrollment["enrollment_code"], "hostname": node_id
    }).json()


def test_owner_retry_resets_attempt_budget_after_lease_exhaustion(monkeypatch, tmp_path):
    setup_security(monkeypatch, tmp_path)
    owner = {"Authorization": "Bearer test-owner-token"}
    with TestClient(app) as client:
        node_a = enroll(client, "retry-node-a")
        node_b = enroll(client, "retry-node-b")
        created = client.post("/api/tasks", headers=owner, json={
            "type": "collect_system_info", "payload": {}
        }).json()
        task_id = created["id"]

        claim = client.post("/api/tasks/claim", headers=headers(node_a), json={})
        assert claim.json()["claimed"] is True
        expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        db.execute("UPDATE tasks SET lease_until = ?, attempts = 3 WHERE id = ?", (expired, task_id))

        exhausted = client.post("/api/tasks/claim", headers=headers(node_b), json={})
        assert exhausted.json()["claimed"] is False
        task = next(row for row in client.get("/api/tasks", headers=owner).json() if row["id"] == task_id)
        assert task["status"] == "failed"

        retry = client.post(f"/api/tasks/{task_id}/retry", headers=owner)
        assert retry.status_code == 200
        task = next(row for row in client.get("/api/tasks", headers=owner).json() if row["id"] == task_id)
        assert task["status"] == "queued"
        assert task["attempts"] == 0

        claimed_again = client.post("/api/tasks/claim", headers=headers(node_b), json={})
        assert claimed_again.json()["claimed"] is True
        assert claimed_again.json()["task"]["attempts"] == 1
