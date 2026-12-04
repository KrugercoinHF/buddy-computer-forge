import importlib.util
import json
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "build_darkmatter_manifest.py"
SPEC = importlib.util.spec_from_file_location("build_darkmatter_manifest", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def _write(root, name, value):
    path = root / name
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _valid_bundle(root):
    evidence = [
        {"evidence_id": "e1", "source_uri": "https://example.com/1", "source_hash": "a" * 64, "captured_at": "2026-12-04T10:00:00+00:00"},
        {"evidence_id": "e2", "source_uri": "https://example.com/2", "source_hash": "b" * 64, "captured_at": "2026-12-04T10:01:00+00:00"},
    ]
    _write(root, "research-approval-request.json", {"approval_id": "research-approval"})
    _write(root, "provider-response.json", {"task_id": "task-1", "agent_profile_id": "agent-1", "status": "LIVE_RESEARCH_CAPTURED_UNVERIFIED", "evidence": evidence})
    _write(root, "ingestion-approval-request.json", {"approval_id": "ingestion-approval"})
    _write(root, "knowledge-core-record.json", {"record_id": "knowledge-1"})
    _write(root, "owner-readback.json", {"live_integration_result": "PASS"})
    _write(root, "boardroom-recommendation.json", {"task_id": "task-1", "recommendation_id": "recommendation-1"})
    _write(root, "boardroom-audit.json", {"live_boardroom_ingestion_result": "PASS", "recommendation": {"task_id": "task-1"}, "audit": {"events": [{"event_type": "DARKMATTER_RECOMMENDATION_RECEIVED"}]}})
    _write(root, "source-hashes.json", [{"evidence_id": x["evidence_id"], "source_hash": x["source_hash"]} for x in evidence])


def test_manifest_passes_only_with_complete_matching_live_bundle(tmp_path, monkeypatch):
    _valid_bundle(tmp_path)
    output = tmp_path / "acceptance-manifest.json"
    monkeypatch.setattr("sys.argv", ["manifest", "--evidence-dir", str(tmp_path), "--task-id", "task-1", "--output", str(output)])
    assert MODULE.main() == 0
    manifest = json.loads(output.read_text(encoding="utf-8"))
    assert manifest["result"] == "PASS"
    assert manifest["owner_decision"] == "NOT_GRANTED"
    assert manifest["execution"] == "NOT_EXECUTED"
    assert all(manifest["checks"].values())


def test_manifest_fails_when_source_hashes_do_not_match(tmp_path, monkeypatch):
    _valid_bundle(tmp_path)
    (tmp_path / "source-hashes.json").write_text(json.dumps([
        {"evidence_id": "e1", "source_hash": "f" * 64},
        {"evidence_id": "e2", "source_hash": "b" * 64},
    ]), encoding="utf-8")
    output = tmp_path / "acceptance-manifest.json"
    monkeypatch.setattr("sys.argv", ["manifest", "--evidence-dir", str(tmp_path), "--task-id", "task-1", "--output", str(output)])
    assert MODULE.main() == 2
    manifest = json.loads(output.read_text(encoding="utf-8"))
    assert manifest["result"] == "FAIL"
    assert manifest["checks"]["source_hashes_match_provider_evidence"] is False


def test_manifest_fails_closed_when_required_artifact_is_missing(tmp_path):
    try:
        MODULE.locate(tmp_path, "provider-response.json")
    except ValueError as exc:
        assert "found 0" in str(exc)
    else:
        raise AssertionError("Missing provider evidence must fail closed.")
