"""Owner-authenticated API for AutoGenius outsourcing workflows."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from buddy.db import execute, fetch_one, fetch_all, init_db
from .orchestrator import orchestrate_intake
from .service import IntakeError
from .qoder_cloud import QoderSettings

router = APIRouter(tags=["outsourcing-agency"])


class IntakeRequest(BaseModel):
    process: str = Field(
        min_length=1,
        max_length=2000,
        description="Describe the business process; do not include personal, payroll, financial-account or credential data.",
    )
    service: str = Field(default="general_operations", max_length=40)
    industry: str = Field(default="unspecified", max_length=100)


class WorkflowResultRequest(BaseModel):
    state: str = Field(pattern="^(review_required|completed|blocked)$")
    summary: str = Field(min_length=1, max_length=2000)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _workflow_payload(workflow_id: str, plan: dict) -> dict:
    """Persist only operational metadata, never the submitted client process text."""
    return {
        "workflow_id": workflow_id,
        "trace_id": plan["trace_id"],
        "service": plan["service"],
        "industry": plan["industry"],
        "coordinator": "AutoGenius",
        "primary_department": plan["routing"]["primary_department"],
        "specialist_assignments": plan["routing"]["specialist_assignments"],
        "recommended_profiles": plan["model_routing"]["recommended_profiles"],
        "workflow_steps": plan["workflow_tracking"]["steps"],
        "execution_enabled": False,
    }


@router.post("/intake")
def create_intake_plan(request: IntakeRequest) -> dict:
    try:
        plan = orchestrate_intake(request.model_dump())
    except IntakeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    init_db()  # Idempotently ensure the task/audit ledger exists.
    workflow_id = str(uuid4())
    created_at = _now()
    metadata = _workflow_payload(workflow_id, plan)
    execute(
        "INSERT INTO tasks (id, mission_id, task_type, payload, status, created_at, approved) "
        "VALUES (?, NULL, ?, ?, ?, ?, ?)",
        (workflow_id, "agency_workflow", json.dumps(metadata), "planned", created_at, 0),
    )
    execute(
        "INSERT INTO audit_events (id, event_type, node_id, task_id, message, created_at) "
        "VALUES (?, ?, NULL, ?, ?, ?)",
        (
            str(uuid4()),
            "AGENCY_WORKFLOW_PLANNED",
            workflow_id,
            json.dumps({
                "trace_id": plan["trace_id"],
                "service": plan["service"],
                "coordinator": "AutoGenius",
                "execution_enabled": False,
            }),
            created_at,
        ),
    )
    plan["workflow_tracking"]["workflow_id"] = workflow_id
    plan["workflow_tracking"]["state"] = "planned"
    plan["workflow_tracking"]["status_url"] = f"/api/bot-departments/agency/workflows/{workflow_id}"
    return plan


@router.get("/providers")
def provider_status() -> dict:
    from .service import PROVIDERS
    return {
        "providers": PROVIDERS,
        "live_inference_enabled": False,
        "provider_calls_enabled": False,
    }


@router.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str) -> dict:
    row = fetch_one(
        "SELECT id, task_type, payload, status, created_at, stdout, stderr "
        "FROM tasks WHERE id = ? AND task_type = 'agency_workflow'",
        (workflow_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    events = fetch_all(
        "SELECT event_type, message, created_at FROM audit_events "
        "WHERE task_id = ? ORDER BY created_at ASC",
        (workflow_id,),
    )
    try:
        metadata = json.loads(row["payload"])
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="workflow metadata is invalid")
    result = None
    if row["stdout"]:
        try:
            result = json.loads(row["stdout"])
        except (TypeError, json.JSONDecodeError):
            result = {"summary": row["stdout"]}
    return {
        "workflow_id": row["id"],
        "trace_id": metadata["trace_id"],
        "coordinator": metadata["coordinator"],
        "service": metadata["service"],
        "state": row["status"],
        "created_at": row["created_at"],
        "specialist_assignments": metadata["specialist_assignments"],
        "recommended_profiles": metadata["recommended_profiles"],
        "steps": metadata["workflow_steps"],
        "result": result,
        "audit_events": [
            {
                "event_type": event["event_type"],
                "details": json.loads(event["message"]),
                "created_at": event["created_at"],
            }
            for event in events
        ],
        "execution_enabled": False,
    }


@router.post("/workflows/{workflow_id}/result")
def record_workflow_result(workflow_id: str, request: WorkflowResultRequest) -> dict:
    row = fetch_one(
        "SELECT id, status FROM tasks WHERE id = ? AND task_type = 'agency_workflow'",
        (workflow_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    if row["status"] != "planned" and row["status"] != "review_required":
        raise HTTPException(status_code=409, detail="workflow result is already final or blocked")
    recorded_at = _now()
    result = {
        "state": request.state,
        "summary": request.summary,
        "recorded_by": "authenticated_owner",
        "recorded_at": recorded_at,
    }
    execute(
        "UPDATE tasks SET status = ?, stdout = ? WHERE id = ? AND task_type = 'agency_workflow'",
        (request.state, json.dumps(result), workflow_id),
    )
    execute(
        "INSERT INTO audit_events (id, event_type, node_id, task_id, message, created_at) "
        "VALUES (?, ?, NULL, ?, ?, ?)",
        (
            str(uuid4()),
            "AGENCY_WORKFLOW_RESULT_RECORDED",
            workflow_id,
            json.dumps(result),
            recorded_at,
        ),
    )
    return {"workflow_id": workflow_id, "result": result, "execution_enabled": False}


@router.get("/qoder/status")
def qoder_connection_status() -> dict:
    """Return safe Qoder readiness metadata; never attempts a provider call."""
    return QoderSettings.from_env().readiness()
