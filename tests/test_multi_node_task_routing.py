import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from buddy import db, main
from buddy.main import app


def setup_security(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "multi-node-test.db")
    monkeypatch.setattr(main, "WORKSPACE_ROOT", tmp_path / "workspace")
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-token")


def owner_headers():
    return {"Authorization": "Bearer test-owner-token"}


def node_headers(node_id, node_token):
    return {"X-Buddy-Node": node_id, "X-Buddy-Node-Token": node_token}


def enroll_node(client, node_id):
    enrollment = client.post(
        "/api/nodes/enrollments",
        headers=owner_headers(),
        json={"node_id": node_id, "name": node_id, "ttl_minutes": 15},
    )
    assert enrollment.status_code == 200
    redeemed = client.post(
        "/api/nodes/enroll",
        json={"enrollment_code": enrollment.json()["enrollment_code"], "hostname": node_id},
    )
    assert redeemed.status_code == 200
    return redeemed.json()


def test_model_task_is_only_claimed_by_its_target_node(monkeypatch, tmp_path):
    setup_security(monkeypatch, tmp_path)
    with TestClient(app) as client:
        first = enroll_node(client, "model-node-a")
        second = enroll_node(client, "model-node-b")

        created = client.post(
            "/api/tasks",
            headers=owner_headers(),
            json={
                "type": "ollama_chat",
                "target_node_id": "model-node-b",
                "payload": {"model": "qwen2.5:7b", "prompt": "Summarise the test fixture."},
            },
        )
        assert created.status_code == 200
        assert created.json()["target_node_id"] == "model-node-b"

        wrong_worker = client.post(
            "/api/tasks/claim", headers=node_headers(first["node_id"], first["node_token"]), json={}
        )
        assert wrong_worker.status_code == 200
        assert wrong_worker.json()["claimed"] is False

        right_worker = client.post(
            "/api/tasks/claim", headers=node_headers(second["node_id"], second["node_token"]), json={}
        )
        assert right_worker.status_code == 200
        assert right_worker.json()["claimed"] is True
        assert right_worker.json()["task"]["target_node_id"] == "model-node-b"
        assert right_worker.json()["task"]["attempts"] == 1


def test_expired_worker_lease_is_reclaimed_by_another_node(monkeypatch, tmp_path):
    setup_security(monkeypatch, tmp_path)
    with TestClient(app) as client:
        first = enroll_node(client, "worker-a")
        second = enroll_node(client, "worker-b")
        created = client.post(
            "/api/tasks", headers=owner_headers(),
            json={"type": "collect_system_info", "payload": {}},
        )
        task_id = created.json()["id"]

        first_claim = client.post(
            "/api/tasks/claim", headers=node_headers(first["node_id"], first["node_token"]), json={}
        )
        assert first_claim.json()["claimed"] is True
        assert first_claim.json()["task"]["attempts"] == 1

        expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        db.execute("UPDATE tasks SET lease_until = ? WHERE id = ?", (expired, task_id))

        second_claim = client.post(
            "/api/tasks/claim", headers=node_headers(second["node_id"], second["node_token"]), json={}
        )
        assert second_claim.json()["claimed"] is True
        assert second_claim.json()["task"]["id"] == task_id
        assert second_claim.json()["task"]["attempts"] == 2
        assert second_claim.json()["task"]["claimed_by"] == second["node_id"]


def test_expired_task_at_attempt_limit_is_failed_not_reissued(monkeypatch, tmp_path):
    setup_security(monkeypatch, tmp_path)
    with TestClient(app) as client:
        first = enroll_node(client, "worker-a")
        second = enroll_node(client, "worker-b")
        created = client.post(
            "/api/tasks", headers=owner_headers(),
            json={"type": "collect_system_info", "payload": {}},
        )
        task_id = created.json()["id"]
        claimed = client.post(
            "/api/tasks/claim", headers=node_headers(first["node_id"], first["node_token"]), json={}
        )
        assert claimed.json()["claimed"] is True
        expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        db.execute(
            "UPDATE tasks SET lease_until = ?, attempts = 3, max_attempts = 3 WHERE id = ?",
            (expired, task_id),
        )

        retry = client.post(
            "/api/tasks/claim", headers=node_headers(second["node_id"], second["node_token"]), json={}
        )
        assert retry.json()["claimed"] is False
        task = next(item for item in client.get("/api/tasks", headers=owner_headers()).json()
                    if item["id"] == task_id)
        assert task["status"] == "failed"
        assert task["stderr"] == "Worker lease expired after maximum attempts"


def test_task_result_rejected_after_lease_expires(monkeypatch, tmp_path):
    setup_security(monkeypatch, tmp_path)
    with TestClient(app) as client:
        node = enroll_node(client, "worker-a")
        created = client.post(
            "/api/tasks", headers=owner_headers(),
            json={"type": "collect_system_info", "payload": {}},
        )
        task_id = created.json()["id"]
        claim = client.post(
            "/api/tasks/claim", headers=node_headers(node["node_id"], node["node_token"]), json={}
        )
        assert claim.json()["claimed"] is True
        expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        db.execute("UPDATE tasks SET lease_until = ? WHERE id = ?", (expired, task_id))
        result = client.post(
            "/api/tasks/result",
            headers=node_headers(node["node_id"], node["node_token"]),
            json={"task_id": task_id, "stdout": "late result", "exit_code": 0},
        )
        assert result.status_code == 409


def test_remote_model_node_target_is_rejected(monkeypatch, tmp_path):
    setup_security(monkeypatch, tmp_path)
    with TestClient(app) as client:
        response = client.post(
            "/api/tasks", headers=owner_headers(),
            json={"type": "ollama_chat", "target_node_id": "not-enrolled",
                  "payload": {"model": "model", "prompt": "hello"}},
        )
        assert response.status_code == 400
