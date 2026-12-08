"""Advisory outsourcing planner. It never executes client work or invokes model providers."""
from __future__ import annotations

from typing import Any

PROVIDERS = {
    "openai": {"status": "not_configured", "role": "reasoning and workflow synthesis"},
    "anthropic": {"status": "not_configured", "role": "independent critique and risk review"},
    "google": {"status": "not_configured", "role": "multimodal document and data analysis"},
    "local": {"status": "not_configured", "role": "private or offline inference"},
}

SERVICE_CATALOG = {
    "payroll": {
        "team": ["HR operations", "Finance", "Compliance reviewer"],
        "workflow": ["Collect approved payroll inputs", "Validate completeness and reconcile changes", "Prepare draft payroll outputs", "Human payroll specialist reviews statutory treatment", "Owner approves any external submission or payment"],
        "gates": ["No employee salary or identity data in this demo", "Qualified human review required for South African tax and labour compliance", "No payslip generation, filing, bank upload or payment execution"],
        "automation": ["Input completeness checks", "Variance detection", "Reconciliation checklist", "Approval reminders"],
    },
    "customer_support": {
        "team": ["Customer operations", "Knowledge management", "Quality reviewer"],
        "workflow": ["Classify incoming requests", "Retrieve approved knowledge", "Draft response", "Escalate sensitive or uncertain cases", "Human approval for refunds or account changes"],
        "gates": ["No customer account changes or refunds", "Personal data minimisation and retention policy required"],
        "automation": ["Ticket triage", "Response drafts", "SLA alerts", "Quality sampling"],
    },
    "content_moderation": {
        "team": ["Trust and safety", "Policy specialist", "Human appeals reviewer"],
        "workflow": ["Apply the supplied policy rubric", "Prioritise uncertain cases", "Draft moderation rationale", "Human reviewer decides", "Record appeal and audit outcome"],
        "gates": ["No automatic bans or irreversible account actions", "Human appeal path required", "Policy and jurisdiction review required"],
        "automation": ["Queue prioritisation", "Duplicate detection", "Policy-linked draft reasons"],
    },
    "general_operations": {
        "team": ["Operations analyst", "Automation engineer", "Service owner"],
        "workflow": ["Map the current process", "Identify repeatable steps", "Propose bounded automation", "Run a human-reviewed pilot", "Measure outcomes before scaling"],
        "gates": ["Owner approval before integrations or external actions", "Least-privilege credentials and audit trail required"],
        "automation": ["Task classification", "Checklist generation", "Status reporting", "Exception routing"],
    },
}

class IntakeError(ValueError):
    pass

def build_service_plan(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic advisory plan from non-sensitive process metadata."""
    process = str(payload.get("process", "")).strip()
    service = str(payload.get("service", "general_operations")).strip().lower()
    industry = str(payload.get("industry", "unspecified")).strip()[:100]
    if not process or len(process) > 2000:
        raise IntakeError("process is required and must be 2,000 characters or fewer")
    if service not in SERVICE_CATALOG:
        raise IntakeError("unsupported service category")
    spec = SERVICE_CATALOG[service]
    return {
        "status": "advisory_plan",
        "service": service,
        "process_summary": process[:500],
        "industry": industry,
        "recommended_team": spec["team"],
        "workflow": spec["workflow"],
        "automation_opportunities": spec["automation"],
        "permission_policy": {
            "default": "read_and_recommend_only",
            "owner_approval_required_for": ["external integrations", "sending messages", "changing records", "financial transactions", "computer operations", "production deployment"],
            "execution_enabled": False,
            "human_review_required": True,
        },
        "risk_and_compliance_gates": spec["gates"],
        "model_routing": {
            "coordinator": "AutoGenius",
            "providers": PROVIDERS,
            "mode": "provider interfaces declared; no live model calls configured",
            "learning": "No training or retention of client data; evaluation datasets must be consented, minimised and separately governed",
        },
        "next_step": "Owner reviews this plan, scopes a sandbox pilot, and separately approves each required integration.",
    }
