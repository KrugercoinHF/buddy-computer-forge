#!/usr/bin/env python3
"""Run a real, two-approval BuddyEco <-> DarkMatter integration test.

This runner never approves requests. An Owner must approve each request in BuddyEco
between phases. It uses the dedicated agent token for research/ingestion and a
separate Owner token only for read-back verification.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

import requests

from buddy.intelligence_pipeline import (
    BoardroomRecommendationClient,
    BuddyEcoClient,
    BraveSearchProvider,
    PipelineError,
    boardroom_recommendation_payload,
    ResearchEvidence,
    create_knowledge_approval,
    create_research_approval,
    execute_research,
    persist_discovery,
    synthesize_evidence,
)

MAX_EVIDENCE = 15


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise PipelineError(f"Required environment variable {name} is not configured.")
    return value


def client() -> BuddyEcoClient:
    return BuddyEcoClient(
        required_env("BUDDY_ECO_API_URL"),
        required_env("BUDDY_ECO_AGENT_TOKEN"),
    )


def load_evidence(path: str) -> list[ResearchEvidence]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = raw.get("evidence") if isinstance(raw, dict) else None
    if not isinstance(rows, list) or not 2 <= len(rows) <= MAX_EVIDENCE:
        raise PipelineError("Evidence file must contain 2–15 real captured evidence records.")
    evidence = [ResearchEvidence(**row) for row in rows]
    if len({item.source_uri for item in evidence}) != len(evidence):
        raise PipelineError("Evidence sources must be distinct.")
    return evidence


def write_json(path: str, value: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(value, indent=2, ensure_ascii=False))


def command_plan(args: argparse.Namespace) -> None:
    result = create_research_approval(
        client(), task_id=args.task_id, agent_id=args.agent_profile_id, queries=args.queries
    )
    result["queries"] = args.queries
    result["approval_instruction"] = (
        "STOP: an active BuddyEco Owner must approve this RESEARCH_EXECUTION request. "
        "This runner does not approve it."
    )
    write_json(args.output, result)


def command_execute(args: argparse.Namespace) -> None:
    plan = json.loads(Path(args.plan_file).read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or not all(k in plan for k in ("task_id", "agent_profile_id", "queries", "resource")):
        raise PipelineError("Plan file is incomplete or malformed.")
    if not args.approval_id:
        raise PipelineError("Supply the approval ID from the saved research plan.")
    if not 1 <= len(plan["queries"]) <= 3:
        raise PipelineError("Saved plan query count is outside the configured limit.")
    evidence = execute_research(
        client(), BraveSearchProvider(required_env("BRAVE_SEARCH_API_KEY")),
        task_id=plan["task_id"], agent_id=plan["agent_profile_id"],
        approval_id=args.approval_id, queries=plan["queries"],
    )
    if len(evidence) < 2:
        raise PipelineError("Live research returned fewer than two independent HTTPS sources.")
    synthesis = synthesize_evidence(
        client(), task_id=plan["task_id"], agent_id=plan["agent_profile_id"],
        evidence=evidence,
    )
    write_json(args.output, {
        "task_id": plan["task_id"],
        "agent_profile_id": plan["agent_profile_id"],
        "specialist_synthesis": synthesis,
        "evidence": [item.as_dict() for item in evidence],
        "evidence_count": len(evidence),
        "status": "LIVE_RESEARCH_CAPTURED_UNVERIFIED",
        "owner_action_required": "Review evidence, then run ingest-plan only if appropriate.",
    })


def command_ingest_plan(args: argparse.Namespace) -> None:
    evidence = load_evidence(args.evidence_file)
    result = create_knowledge_approval(
        client(), task_id=args.task_id, term=args.term,
        evidence=evidence, confidence=args.confidence,
    )
    result["task_id"] = args.task_id
    result["term"] = args.term
    result["approval_instruction"] = (
        "STOP: an active BuddyEco Owner must approve this separate KNOWLEDGE_INGESTION request. "
        "This runner does not approve it."
    )
    write_json(args.output, result)


def command_persist(args: argparse.Namespace) -> None:
    evidence = load_evidence(args.evidence_file)
    result = persist_discovery(
        client(), task_id=args.task_id, approval_id=args.approval_id,
        term=args.term, evidence=evidence, confidence=args.confidence,
    )
    record = result.get("record", {}) if isinstance(result, dict) else {}
    if not isinstance(record, dict) or not record.get("id"):
        raise PipelineError("BuddyEco did not return a persisted Knowledge Core record ID.")
    write_json(args.output, {
        "record_id": record["id"],
        "status": record.get("status"),
        "origin": record.get("origin"),
        "evidence_count": len(record.get("evidence", [])),
        "approval_consumed": True,
        "owner_readback_required": True,
    })


def command_verify(args: argparse.Namespace) -> None:
    base = required_env("BUDDY_ECO_API_URL").rstrip("/")
    token = required_env("BUDDY_ECO_OWNER_TOKEN")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        identity_response = requests.get(
            base + "/v1/auth/me", headers=headers, timeout=(3.0, 10.0),
            verify=True, allow_redirects=False,
        )
        if identity_response.is_redirect:
            raise PipelineError("BuddyEco identity endpoint redirected; verification stopped.")
        identity_response.raise_for_status()
        identity = identity_response.json()
        if str(identity.get("role", "")).lower() != "owner":
            raise PipelineError("Read-back credential is not an authenticated Owner identity.")

        response = requests.get(
            base + f"/v1/knowledge/records/{args.record_id}",
            headers=headers, timeout=(3.0, 10.0), verify=True,
            allow_redirects=False,
        )
        if response.is_redirect:
            raise PipelineError("Knowledge record endpoint redirected; verification stopped.")
        response.raise_for_status()
        record = response.json()
    except requests.RequestException as exc:
        raise PipelineError("Live BuddyEco Owner read-back failed; credentials were not logged.") from exc

    evidence = record.get("evidence", [])
    checks = {
        "owner_identity_verified": True,
        "record_id_matches": record.get("id") == args.record_id,
        "record_is_pending_review": record.get("status") == "PENDING_REVIEW",
        "record_origin_is_darkmatter": record.get("origin") == "DARKMATTER",
        "minimum_two_evidence_records": isinstance(evidence, list) and len(evidence) >= 2,
        "all_evidence_unverified": isinstance(evidence, list) and all(
            item.get("verification_status") == "UNVERIFIED" for item in evidence
        ),
        "source_hashes_present": isinstance(evidence, list) and all(
            len(str(item.get("source_hash", ""))) == 64 for item in evidence
        ),
        "captured_timestamps_present": isinstance(evidence, list) and all(
            bool(item.get("captured_at")) for item in evidence
        ),
    }
    result = {
        "record_id": args.record_id,
        "owner_email": identity.get("email"),
        "record_status": record.get("status"),
        "evidence_count": len(evidence) if isinstance(evidence, list) else 0,
        "checks": checks,
        "live_integration_result": "PASS" if all(checks.values()) else "FAIL",
        "decision_boundary": "Record remains PENDING_REVIEW; only the Owner may approve or reject it.",
    }
    write_json(args.output, {
        **result,
        "owner_identity": identity,
        "knowledge_core_record": record,
    })
    if not all(checks.values()):
        raise PipelineError("One or more live read-back assertions failed.")


def command_boardroom(args: argparse.Namespace) -> None:
    artifact = json.loads(Path(args.evidence_file).read_text(encoding="utf-8"))
    evidence = load_evidence(args.evidence_file)
    synthesis = artifact.get("specialist_synthesis")
    synthesis_text = synthesis.get("text") if isinstance(synthesis, dict) else None
    payload = boardroom_recommendation_payload(
        task_id=args.task_id, term=args.term, evidence=evidence,
        confidence=args.confidence, knowledge_record_id=args.knowledge_record_id,
        specialist_synthesis=synthesis_text,
    )
    sink = BoardroomRecommendationClient(
        required_env("BUDDY_BOARDROOM_RECOMMENDATION_URL"),
        required_env("BUDDY_BOARDROOM_RECOMMENDATION_TOKEN"),
    )
    result = sink.publish(payload)
    recommendation = result.get("recommendation") if isinstance(result, dict) else None
    if not isinstance(recommendation, dict) or not recommendation.get("id"):
        raise PipelineError("Boardroom did not return a persisted recommendation ID.")
    write_json(args.output, {
        "recommendation_id": recommendation["id"],
        "task_id": recommendation.get("task_id"),
        "knowledge_record_id": recommendation.get("knowledge_record_id"),
        "status": recommendation.get("status"),
        "payload_sha256": recommendation.get("payload_sha256"),
        "evidence_count": len(recommendation.get("evidence", [])),
        "provider_deliberation": recommendation.get("provider_deliberation"),
        "owner_action_required": "Open the Boardroom /recommendations page and inspect the actual record. No live deliberation was triggered.",
    })


def command_verify_boardroom(args: argparse.Namespace) -> None:
    base = required_env("BOARDROOM_API_URL").rstrip("/")
    token = required_env("BOARDROOM_OWNER_TOKEN")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        response = requests.get(
            base + f"/api/recommendations/{args.recommendation_id}",
            headers=headers, timeout=(3.0, 10.0), verify=True, allow_redirects=False,
        )
        if response.is_redirect:
            raise PipelineError("Boardroom recommendation endpoint redirected; verification stopped.")
        response.raise_for_status()
        record = response.json()
        audit_response = requests.get(
            base + f"/api/recommendations/{args.recommendation_id}/audit",
            headers=headers, timeout=(3.0, 10.0), verify=True, allow_redirects=False,
        )
        if audit_response.is_redirect:
            raise PipelineError("Boardroom audit endpoint redirected; verification stopped.")
        audit_response.raise_for_status()
        audit = audit_response.json()
    except requests.RequestException as exc:
        raise PipelineError("Live Boardroom Owner read-back failed; credentials were not logged.") from exc
    events = audit.get("events", [])
    checks = {
        "recommendation_id_matches": record.get("id") == args.recommendation_id,
        "real_task_id_present": bool(record.get("task_id")),
        "knowledge_record_link_present": bool(record.get("knowledge_record_id")),
        "status_waits_for_boardroom_owner": record.get("status") == "pending_boardroom_review",
        "no_provider_deliberation_claimed": record.get("provider_deliberation") is None,
        "execution_disabled": record.get("execution") == "not_executed",
        "evidence_count_at_least_two": isinstance(record.get("evidence"), list) and len(record["evidence"]) >= 2,
        "ingestion_audit_present": any(
            item.get("event_type") == "DARKMATTER_RECOMMENDATION_RECEIVED" for item in events
        ),
    }
    result = {
        "recommendation_id": args.recommendation_id,
        "status": record.get("status"),
        "evidence_count": len(record.get("evidence", [])),
        "audit_event_count": len(events),
        "checks": checks,
        "live_boardroom_ingestion_result": "PASS" if all(checks.values()) else "FAIL",
        "recommendation": record,
        "audit": audit,
        "next_owner_action": "Inspect evidence, then explicitly invoke live deliberation in the Boardroom UI. No provider call has yet been made.",
    }
    write_json(args.output, result)
    if not all(checks.values()):
        raise PipelineError("One or more live Boardroom read-back assertions failed.")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    plan = commands.add_parser("plan", help="Create a real Owner-gated research request.")
    plan.add_argument("--task-id", required=True)
    plan.add_argument("--agent-profile-id", required=True)
    plan.add_argument("--queries", nargs="+", required=True)
    plan.add_argument("--output", default="artifacts/darkmatter-research-plan.json")
    plan.set_defaults(func=command_plan)

    execute = commands.add_parser("execute", help="Execute only after Owner approval.")
    execute.add_argument("--plan-file", required=True)
    execute.add_argument("--approval-id", required=True)
    execute.add_argument("--output", default="artifacts/darkmatter-evidence.json")
    execute.set_defaults(func=command_execute)

    ingest = commands.add_parser("ingest-plan", help="Request the separate ingestion approval.")
    ingest.add_argument("--task-id", required=True)
    ingest.add_argument("--term", required=True)
    ingest.add_argument("--evidence-file", required=True)
    ingest.add_argument("--confidence", type=float, default=0.5)
    ingest.add_argument("--output", default="artifacts/darkmatter-ingestion-plan.json")
    ingest.set_defaults(func=command_ingest_plan)

    persist = commands.add_parser("persist", help="Persist only after the second Owner approval.")
    persist.add_argument("--task-id", required=True)
    persist.add_argument("--term", required=True)
    persist.add_argument("--approval-id", required=True)
    persist.add_argument("--evidence-file", required=True)
    persist.add_argument("--confidence", type=float, default=0.5)
    persist.add_argument("--output", default="artifacts/darkmatter-persisted-record.json")
    persist.set_defaults(func=command_persist)

    verify = commands.add_parser("verify", help="Read the persisted record using an Owner token.")
    verify.add_argument("--record-id", required=True)
    verify.add_argument("--output", default="artifacts/darkmatter-owner-readback.json")
    verify.set_defaults(func=command_verify)

    boardroom = commands.add_parser("boardroom", help="Publish a persisted Knowledge Core candidate to the real Boardroom API.")
    boardroom.add_argument("--task-id", required=True)
    boardroom.add_argument("--term", required=True)
    boardroom.add_argument("--knowledge-record-id", required=True)
    boardroom.add_argument("--evidence-file", required=True)
    boardroom.add_argument("--confidence", type=float, default=0.5)
    boardroom.add_argument("--output", default="artifacts/darkmatter-boardroom-record.json")
    boardroom.set_defaults(func=command_boardroom)

    verify_boardroom = commands.add_parser("verify-boardroom", help="Read back the Boardroom record and audit using the Owner identity.")
    verify_boardroom.add_argument("--recommendation-id", required=True)
    verify_boardroom.add_argument("--output", default="artifacts/darkmatter-boardroom-audit.json")
    verify_boardroom.set_defaults(func=command_verify_boardroom)
    return root


if __name__ == "__main__":
    args = parser().parse_args()
    try:
        args.func(args)
    except (PipelineError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"LIVE_INTEGRATION_BLOCKED: {exc}", file=sys.stderr)
        raise SystemExit(2)
