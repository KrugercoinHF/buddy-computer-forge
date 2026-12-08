"""AutoGenius orchestration for governed outsourcing intake.

This module coordinates deterministic department routing and advisory service
planning. It records workflow metadata only; client process text is not stored,
and no model/provider or external action is invoked.
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

from bot_departments.router import route_task
from .service import build_service_plan

TEAM_DEPARTMENTS = {
    "HR operations": "operations",
    "Finance": "finance",
    "Compliance reviewer": "knowledge",
    "Customer operations": "operations",
    "Knowledge management": "knowledge",
    "Quality reviewer": "battle",
    "Trust and safety": "operations",
    "Policy specialist": "knowledge",
    "Human appeals reviewer": "battle",
    "Operations analyst": "operations",
    "Automation engineer": "engineering",
    "Service owner": "executive",
}

MODEL_RECOMMENDATIONS = {
    "payroll": ["local", "openai"],
    "customer_support": ["openai", "local"],
    "content_moderation": ["local", "anthropic"],
    "general_operations": ["openai", "local"],
}


def orchestrate_intake(payload: dict[str, Any]) -> dict[str, Any]:
    """Build an AutoGenius-routed, auditable workflow recommendation."""
    plan = build_service_plan(payload)
    trace_id = str(uuid4())
    primary = route_task(
        f"{plan['service']} outsourcing workflow: {payload['process']}"
    )
    assignments = []
    for role in plan["recommended_team"]:
        department_id = TEAM_DEPARTMENTS[role]
        decision = route_task(
            f"{plan['service']} {role} workflow assignment",
            department=department_id,
        )
        assignments.append({
            "role": role,
            "department": decision["department"],
            "department_name": decision["name"],
            "capabilities": decision["capabilities"],
            "decision": decision["decision"],
            "execution_enabled": False,
        })

    plan["status"] = "workflow_planned"
    plan["coordinator"] = "AutoGenius"
    plan["trace_id"] = trace_id
    plan["routing"] = {
        "primary_department": primary["department"],
        "primary_department_name": primary["name"],
        "primary_decision": primary["decision"],
        "specialist_assignments": assignments,
    }
    plan["model_routing"] = {
        **plan["model_routing"],
        "recommended_profiles": MODEL_RECOMMENDATIONS[plan["service"]],
        "selection_mode": "deterministic advisory recommendation",
        "provider_calls_enabled": False,
    }
    plan["workflow_tracking"] = {
        "state": "planned",
        "steps": [
            {"id": f"step-{index + 1}", "title": title, "state": "pending"}
            for index, title in enumerate(plan["workflow"])
        ],
        "result": None,
    }
    plan["permission_policy"]["execution_enabled"] = False
    plan["next_step"] = (
        "Owner reviews the workflow and explicitly authorizes any separately "
        "scoped integration or consequential action."
    )
    return plan
