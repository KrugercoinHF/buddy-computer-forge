"""Bounded outsourcing-agency intake and permission recommendation demo.

This module is intentionally advisory-only. It does not execute business,
payroll, financial, browser, shell, or computer operations.
"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any


SERVICE_CATALOG: list[dict[str, Any]] = [
    {"id": "payroll", "name": "Payroll operations support", "description": "Input checks, exception triage, reconciliation drafts and GL preparation.", "human_gate": "Qualified local payroll/compliance review required before any live processing."},
    {"id": "finance", "name": "Finance operations", "description": "Invoice handling, reconciliation support, reporting preparation and variance triage.", "human_gate": "Finance owner approval required for record changes, payments and statutory actions."},
    {"id": "customer_support", "name": "Customer support operations", "description": "Ticket triage, knowledge retrieval, response drafts and service-level monitoring.", "human_gate": "Human approval required before external messages or account changes."},
    {"id": "business_operations", "name": "Business operations", "description": "Process mapping, workflow automation, task coordination and quality checks.", "human_gate": "Owner approval required before changing production processes or records."},
    {"id": "research", "name": "Research and intelligence", "description": "Market research, source synthesis, competitor monitoring and decision briefs.", "human_gate": "Source verification and human review before consequential decisions."},
    {"id": "sales_marketing", "name": "Sales and marketing operations", "description": "Lead research, campaign drafts, CRM hygiene suggestions and performance reporting.", "human_gate": "Human approval required before contacting leads or publishing campaigns."},
    {"id": "software_engineering", "name": "Software engineering", "description": "Code analysis, implementation proposals, test generation and review support.", "human_gate": "Pull-request review and owner approval required for merges and deployment."},
    {"id": "it_support", "name": "IT and computer operations", "description": "Device inventory, troubleshooting plans, runbook drafts and monitored task proposals.", "human_gate": "Explicit device-scoped approval required; computer execution is disabled in this demo."},
    {"id": "document_admin", "name": "Document and administration", "description": "Document classification, data extraction drafts, filing suggestions and admin workflows.", "human_gate": "Data access and external sharing require explicit approval."},
]

TEAM_SIZES = {"1-10", "11-50", "51-200", "201-500", "500+"}
DATA_CLASSES = {"public", "internal", "confidential", "restricted"}

SERVICE_PLAYBOOKS: dict[str, dict[str, Any]] = {
    "payroll": {
        "workflow": "Payroll operations support",
        "opportunities": [
            ("Input completeness checks", "Flag missing or inconsistent payroll inputs before a qualified payroll operator reviews them.", "Approved field map and test data"),
            ("Exception and variance triage", "Surface unusual period-to-period changes for human investigation; never auto-correct pay.", "Validated historical totals and an agreed tolerance policy"),
            ("Reconciliation draft", "Prepare a reviewable payroll-to-ledger reconciliation draft.", "Finance-approved chart of accounts and reconciliation rules"),
            ("GL export preparation", "Prepare a non-posting general-ledger export preview for finance review.", "Test environment and approved export format"),
        ],
        "models": ["document_extraction", "classification", "anomaly_detection", "forecasting"],
        "gates": [
            "A jurisdiction-qualified payroll professional must approve rules and calculations.",
            "A human must approve every payroll run, payslip release, statutory submission and payment.",
            "Employee identifiers, bank details and raw salary records must not be entered into this demo.",
            "No legal, tax or labour-compliance conclusion is produced by this prototype.",
        ],
    },
    "finance": {
        "workflow": "Finance operations",
        "opportunities": [
            ("Invoice data extraction", "Extract draft fields from approved sample documents for review.", "Redacted sample documents and a field schema"),
            ("Reconciliation assistance", "Match candidate transactions and produce an exception queue.", "Scoped read-only data and approved matching rules"),
            ("Variance detection", "Highlight unusual values for a finance owner to investigate.", "Validated baseline and review thresholds"),
            ("Management reporting draft", "Prepare a draft summary with traceable source references.", "Approved reporting definitions"),
        ],
        "models": ["document_extraction", "classification", "anomaly_detection", "forecasting"],
        "gates": ["Finance owner review before any posting or adjustment.", "Payment initiation and bank-account changes remain blocked."],
    },
    "customer_support": {
        "workflow": "Customer support operations",
        "opportunities": [
            ("Ticket classification", "Group incoming requests by topic and urgency.", "Approved support taxonomy"),
            ("Knowledge suggestions", "Retrieve approved help content for agent review.", "Curated, access-controlled knowledge base"),
            ("Response drafting", "Prepare consistent response drafts for a human agent.", "Approved tone and escalation rules"),
            ("SLA queue monitoring", "Flag at-risk queues for a supervisor.", "Defined SLA policy and event data"),
        ],
        "models": ["classification", "retrieval_ranking", "language_generation", "forecasting"],
        "gates": ["Human approval before customer messages, refunds or account changes.", "Personal data access requires a documented purpose and retention policy."],
    },
    "business_operations": {
        "workflow": "Business operations",
        "opportunities": [
            ("Process mapping", "Turn a process description into steps, owners and hand-off points.", "A process owner and agreed scope"),
            ("Task routing", "Recommend specialist roles using a capability registry.", "Maintained capability and permission registry"),
            ("Exception management", "Create a review queue for tasks that do not meet defined rules.", "Approved exception and escalation criteria"),
            ("Performance reporting", "Draft workload and service-level summaries.", "Defined operational metrics"),
        ],
        "models": ["classification", "process_mining", "recommendation_ranking", "forecasting"],
        "gates": ["Owner approval before workflow changes or external commitments.", "Keep a manual fallback for critical processes."],
    },
    "research": {
        "workflow": "Research and intelligence",
        "opportunities": [
            ("Question decomposition", "Split an objective into checkable research questions.", "Clear decision question"),
            ("Source synthesis", "Compare independent sources and record evidence gaps.", "Source allowlist and citation requirements"),
            ("Signal monitoring", "Identify changes for analyst verification.", "Approved sources and alert thresholds"),
            ("Decision brief drafting", "Prepare options, risks and next steps for an owner.", "Named decision owner"),
        ],
        "models": ["retrieval_ranking", "classification", "language_generation"],
        "gates": ["Verify important claims against source material.", "Do not turn model-generated suggestions into facts without review."],
    },
    "sales_marketing": {
        "workflow": "Sales and marketing operations",
        "opportunities": [
            ("Lead research", "Prepare a research brief from approved public business information.", "Approved sources and lawful-use review"),
            ("Campaign drafting", "Create draft copy and campaign variants.", "Brand and claims review"),
            ("CRM hygiene suggestions", "Identify incomplete or duplicate records without changing them.", "Scoped, read-only CRM access"),
            ("Performance summaries", "Explain campaign trends and possible tests.", "Reliable analytics definitions"),
        ],
        "models": ["classification", "recommendation_ranking", "forecasting", "language_generation"],
        "gates": ["Human approval before outreach, publication or CRM writes.", "Consent and marketing-law requirements must be reviewed by the business."],
    },
    "software_engineering": {
        "workflow": "Software engineering",
        "opportunities": [
            ("Repository discovery", "Map modules, dependencies and ownership.", "Read-only repository access"),
            ("Code and test drafts", "Propose changes with focused tests.", "Isolated feature branch"),
            ("Independent review", "Check security, correctness and maintainability.", "Separate reviewer role"),
            ("Release readiness", "Prepare a release checklist and rollback plan.", "CI evidence and owner sign-off"),
        ],
        "models": ["code_reasoning", "classification", "test_generation", "ranking"],
        "gates": ["No merge, secret change or deployment without explicit owner approval.", "Untrusted pull-request code must not receive production secrets."],
    },
    "it_support": {
        "workflow": "IT and computer operations",
        "opportunities": [
            ("Asset and health summaries", "Summarise approved inventory and health signals.", "Authenticated, device-scoped read-only connection"),
            ("Troubleshooting plans", "Prepare reversible steps and rollback notes.", "Approved runbooks"),
            ("Task proposals", "Queue a proposed device action for owner review.", "Device identity and narrowly scoped capability"),
            ("Operational monitoring", "Flag service or device anomalies.", "Defined health signals and alert policy"),
        ],
        "models": ["classification", "anomaly_detection", "recommendation_ranking"],
        "gates": ["No shell, browser, file-system or device action is executed by this demo.", "Device actions require a short-lived, device-scoped approval in a separately reviewed executor."],
    },
    "document_admin": {
        "workflow": "Document and administration",
        "opportunities": [
            ("Document classification", "Suggest document categories for human confirmation.", "Approved document taxonomy"),
            ("Field extraction drafts", "Extract non-sensitive sample fields into a reviewable draft.", "Redacted sample documents"),
            ("Workflow reminders", "Identify missing steps and deadlines.", "Approved process calendar"),
            ("Quality checks", "Flag missing fields and inconsistent versions.", "Document rules and named owner"),
        ],
        "models": ["document_extraction", "classification", "anomaly_detection"],
        "gates": ["Do not upload identity documents, credentials or confidential records to this demo.", "Human approval before filing, sharing or modifying source documents."],
    },
}

AGENT_SCOPES: dict[str, set[str]] = {
    "coordinator": {"classify_request", "recommend_plan", "delegate_task"},
    "analyst": {"inspect_metadata", "read_anonymised_sample", "summarise", "draft_recommendation"},
    "service_specialist": {"draft_output", "prepare_reconciliation_draft", "flag_exception"},
    "quality_reviewer": {"review_draft", "compare_checks"},
    "operations_agent": {"queue_approved_task"},
    "computer_agent": {"propose_computer_operation"},
}

ADVISORY_ACTIONS = {
    "classify_request", "recommend_plan", "delegate_task", "inspect_metadata",
    "read_anonymised_sample", "summarise", "draft_recommendation",
    "draft_output", "prepare_reconciliation_draft", "flag_exception",
    "review_draft", "compare_checks", "queue_approved_task",
    "propose_computer_operation",
}
APPROVAL_ACTIONS = {
    "modify_business_record": ["process_owner", "independent_reviewer"],
    "send_external_message": ["process_owner"],
    "control_computer": ["owner", "device_scope_reviewer"],
    "deploy_release": ["owner", "independent_security_reviewer"],
}
BLOCKED_ACTIONS = {
    "submit_payroll": "Payroll submission is outside this demo and requires a separately reviewed payroll platform and qualified human sign-off.",
    "file_statutory_return": "Statutory filing is disabled; a qualified local compliance professional must verify and submit it.",
    "make_payment": "Money movement is blocked. No payment adapter or authority is available.",
    "sign_off_compliance": "An AI agent cannot provide the required human compliance sign-off.",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(payload: dict[str, Any], key: str, *, required: bool = False, limit: int = 600) -> str:
    value = payload.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key} must be text.")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{key} is required.")
    if len(value) > limit:
        raise ValueError(f"{key} must be no more than {limit} characters.")
    return value


class IntakeIndex:
    """Keep only minimal non-contact metadata; never retain process text or documents."""

    def __init__(self) -> None:
        self._items: list[dict[str, str]] = []
        self._lock = threading.Lock()

    def add(self, item: dict[str, str]) -> None:
        with self._lock:
            self._items.append(dict(item))
            self._items = self._items[-100:]

    def list(self) -> list[dict[str, str]]:
        with self._lock:
            return [dict(item) for item in self._items]


INTAKE_INDEX = IntakeIndex()


def get_catalog() -> dict[str, Any]:
    return {
        "services": [dict(item) for item in SERVICE_CATALOG],
        "team_sizes": sorted(TEAM_SIZES),
        "data_classes": sorted(DATA_CLASSES),
        "mode": "advisory_demo",
    }


def create_intake(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Request must be a JSON object.")
    allowed = {"company", "country", "service", "process", "outcome", "team_size", "systems", "data_classification"}
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ValueError("Unsupported fields. Do not submit contact details, credentials, employee records or raw documents.")

    company = _text(payload, "company", limit=120) or "Company not specified"
    country = _text(payload, "country", required=True, limit=80)
    service = _text(payload, "service", required=True, limit=40)
    process = _text(payload, "process", required=True, limit=800)
    outcome = _text(payload, "outcome", required=True, limit=500)
    systems = _text(payload, "systems", limit=300)
    team_size = _text(payload, "team_size", required=True, limit=20)
    data_classification = _text(payload, "data_classification", required=True, limit=30).lower()

    if service not in SERVICE_PLAYBOOKS:
        raise ValueError("Select a service from the agency catalogue.")
    if team_size not in TEAM_SIZES:
        raise ValueError("team_size must be one of the listed ranges.")
    if data_classification not in DATA_CLASSES:
        raise ValueError("Select a valid data classification.")

    playbook = SERVICE_PLAYBOOKS[service]
    sensitive = data_classification in {"confidential", "restricted"}
    risk_level = "R2" if sensitive or service in {"payroll", "finance", "it_support"} else "R1"
    opportunities = [
        {"name": name, "suggestion": suggestion, "prerequisite": prerequisite, "mode": "proposal_only"}
        for name, suggestion, prerequisite in playbook["opportunities"]
    ]
    model_candidates = [
        {
            "capability": capability,
            "purpose": _model_purpose(capability, service),
            "status": "proposed_not_connected",
        }
        for capability in playbook["models"]
    ]
    gates = list(playbook["gates"])
    if sensitive:
        gates.insert(0, "Complete a data-protection, lawful-purpose, access-control and retention review before any data connection.")
    gates.extend([
        "External messages, record changes, computer operations, merges and deployments require separate scoped owner approval.",
        "Approval records intent only; execution remains disabled until a separately reviewed adapter is enabled.",
    ])

    intake_id = "int-" + uuid.uuid4().hex[:12]
    response = {
        "intake_id": intake_id,
        "created_at": _now(),
        "status": "recommendation_ready_for_owner_review",
        "company": company,
        "country": country,
        "service": service,
        "service_name": next(x["name"] for x in SERVICE_CATALOG if x["id"] == service),
        "team_size": team_size,
        "process_summary": process,
        "desired_outcome": outcome,
        "systems_declared": systems or "Not specified",
        "risk_level": risk_level,
        "decision_basis": "deterministic_rules_only",
        "recommended_team": [
            {"role": "AutoGenius coordinator", "responsibility": "Own task routing, model policy and budget checks."},
            {"role": "Service analyst", "responsibility": "Map the current process, data boundaries and measurable outcome."},
            {"role": "Domain specialist", "responsibility": "Prepare service-specific drafts and exception queues."},
            {"role": "Independent quality reviewer", "responsibility": "Challenge assumptions, verify outputs and record gaps."},
            {"role": "Client process owner", "responsibility": "Approve scope, access, external actions and acceptance."},
        ],
        "automation_opportunities": opportunities,
        "model_plan": {
            "active_engine": "rules-baseline-v1",
            "active_engine_kind": "deterministic_rules",
            "candidate_ml_capabilities": model_candidates,
            "provider_calls_enabled": False,
            "training_enabled": False,
            "note": "No ML model was called or trained. Connect a reviewed provider/local model adapter only after consent, budget, data and evaluation gates are approved.",
        },
        "delivery_plan": [
            {"stage": "1 · Discover", "output": "Process map, scope, baseline metrics and risk assessment."},
            {"stage": "2 · Design", "output": "Human-reviewed automation plan, roles, data contract and rollback path."},
            {"stage": "3 · Sandbox pilot", "output": "Synthetic or redacted test data, measurable acceptance tests and exception review."},
            {"stage": "4 · Controlled operation", "output": "Owner-approved tasks, limited permissions, audit trail and human fallback."},
            {"stage": "5 · Improve", "output": "Quality, cost, latency and drift review before expanding autonomy."},
        ],
        "human_gates": gates,
        "safety": {
            "simulation_only": True,
            "raw_documents_stored": False,
            "contact_details_collected": False,
            "employee_or_salary_data_requested": False,
            "external_actions_enabled": False,
            "computer_execution_enabled": False,
            "financial_transactions_enabled": False,
        },
    }
    INTAKE_INDEX.add({
        "intake_id": intake_id,
        "service": service,
        "country": country,
        "created_at": response["created_at"],
        "status": response["status"],
    })
    return response


def _model_purpose(capability: str, service: str) -> str:
    descriptions = {
        "document_extraction": "Extract structured draft fields from approved, redacted documents.",
        "classification": "Classify requests or records using an approved taxonomy.",
        "anomaly_detection": "Flag unusual patterns for human investigation, not automatic correction.",
        "forecasting": "Estimate workload or trends after data quality and bias evaluation.",
        "retrieval_ranking": "Rank approved knowledge sources with provenance.",
        "language_generation": "Draft text for review; never send or publish automatically.",
        "process_mining": "Discover workflow bottlenecks from approved event logs.",
        "recommendation_ranking": "Rank candidate workflow improvements with an explanation.",
        "code_reasoning": "Assist engineering analysis on isolated, reviewed source snapshots.",
        "test_generation": "Draft tests that must pass independent CI and code review.",
        "ranking": "Prioritise candidate work using validated criteria.",
    }
    return descriptions.get(capability, f"Candidate {capability.replace('_', ' ')} model capability for {service}.")


def check_agent_permission(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Request must be a JSON object.")
    role = _text(payload, "agent_role", required=True, limit=40)
    action = _text(payload, "action", required=True, limit=60)
    resource_scope = _text(payload, "resource_scope", required=True, limit=160)
    if role not in AGENT_SCOPES:
        return _permission_result("deny", False, "Unknown agent role; fail closed.", [])
    if action in BLOCKED_ACTIONS:
        return _permission_result("blocked", False, BLOCKED_ACTIONS[action], ["qualified_human_owner"])
    if action in APPROVAL_ACTIONS:
        return _permission_result(
            "approval_required", True,
            "This role cannot execute the action. A scoped, expiring, task-bound owner approval and a separately reviewed adapter would be required.",
            APPROVAL_ACTIONS[action],
        )
    if action not in ADVISORY_ACTIONS:
        return _permission_result("deny", False, "Unknown action; fail closed.", [])
    if action not in AGENT_SCOPES[role]:
        return _permission_result("deny", False, "Action is outside this agent role's registered scope.", [])
    if not resource_scope:
        return _permission_result("deny", False, "A non-empty resource scope is required.", [])
    return _permission_result(
        "allow_advisory", False,
        "Allowed for the declared scope as an advisory/draft operation only.",
        [],
    )


def _permission_result(policy: str, approval_required: bool, reason: str, approvals: list[str]) -> dict[str, Any]:
    return {
        "policy": policy,
        "allowed": policy == "allow_advisory",
        "approval_required": approval_required,
        "required_approvals": approvals,
        "reason": reason,
        "execution_enabled": False,
        "provider_calls_enabled": False,
        "computer_execution_enabled": False,
    }


def list_intakes() -> dict[str, Any]:
    return {"items": INTAKE_INDEX.list(), "retention": "minimal_in_memory_metadata_only"}
