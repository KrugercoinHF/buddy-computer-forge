#!/usr/bin/env python3
"""Build a fail-closed acceptance manifest from downloaded live phase artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone


REQUIRED = (
    "research-approval-request.json",
    "provider-response.json",
    "ingestion-approval-request.json",
    "knowledge-core-record.json",
    "owner-readback.json",
    "boardroom-recommendation.json",
    "boardroom-audit.json",
    "source-hashes.json",
)


def locate(root: Path, name: str) -> Path:
    matches = list(root.rglob(name))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one {name}; found {len(matches)}.")
    return matches[0]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--output", default="evidence/acceptance-manifest.json")
    args = parser.parse_args()

    root = Path(args.evidence_dir)
    artifacts = {name: locate(root, name) for name in REQUIRED}
    values = {name: read_json(path) for name, path in artifacts.items()}

    research = values["research-approval-request.json"]
    provider = values["provider-response.json"]
    ingestion = values["ingestion-approval-request.json"]
    knowledge = values["knowledge-core-record.json"]
    owner = values["owner-readback.json"]
    boardroom = values["boardroom-recommendation.json"]
    audit = values["boardroom-audit.json"]
    hashes = values["source-hashes.json"]

    checks = {
        "research_approval_request_recorded": bool(research.get("approval_id")),
        "provider_research_is_live_and_attributed": (
            provider.get("status") == "LIVE_RESEARCH_CAPTURED_UNVERIFIED"
            and bool(provider.get("agent_profile_id"))
            and isinstance(provider.get("evidence"), list)
            and len(provider["evidence"]) >= 2
        ),
        "ingestion_approval_request_recorded": bool(ingestion.get("approval_id")),
        "knowledge_record_persisted": bool(knowledge.get("record_id")),
        "owner_readback_passed": owner.get("live_integration_result") == "PASS",
        "boardroom_recommendation_persisted": bool(boardroom.get("recommendation_id")),
        "boardroom_audit_verified": audit.get("live_boardroom_ingestion_result") == "PASS"
            and bool(audit.get("audit", {}).get("events")),
        "source_hashes_match_provider_evidence": (
            isinstance(hashes, list)
            and isinstance(provider.get("evidence"), list)
            and len({
                (str(x.get("evidence_id")), str(x.get("source_hash")))
                for x in hashes if isinstance(x, dict)
            }) >= 2
            and {
                (str(x.get("evidence_id")), str(x.get("source_hash")))
                for x in hashes if isinstance(x, dict)
            } == {
                (str(x.get("evidence_id")), str(x.get("source_hash")))
                for x in provider.get("evidence", []) if isinstance(x, dict)
            }
        ),
        "task_ids_consistent": (
            provider.get("task_id") == args.task_id
            and boardroom.get("task_id") == args.task_id
            and audit.get("recommendation", {}).get("task_id") == args.task_id
        ),
    }
    file_hashes = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in artifacts.items()
    }
    manifest = {
        "schema_version": "buddy.darkmatter.acceptance-manifest.v1",
        "task_id": args.task_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "result": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "artifacts": file_hashes,
        "owner_decision": "NOT_GRANTED",
        "execution": "NOT_EXECUTED",
        "note": "PASS means the live integration evidence was collected and cross-checked; it does not approve the recommendation or authorize execution.",
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
