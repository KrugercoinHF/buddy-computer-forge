"""Dark Matter Core workspace with read-only status snapshots and governed research routes.

Run on loopback only:
    uvicorn buddy.darkmatter_workspace:app --host 127.0.0.1 --port 8762

Research and Knowledge Core writes require a local control token plus distinct
BuddyEco Owner approvals. No route can approve a request or execute arbitrary
agent, shell, computer-control, deployment or repository actions.
"""
from __future__ import annotations

import os
import hmac
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .darkmatter import DarkMatterEngine, Evidence
from .intelligence_pipeline import (
    BoardroomRecommendationClient, BuddyEcoClient, BraveSearchProvider,
    PipelineError, ResearchEvidence, boardroom_recommendation_payload, synthesize_evidence,
    create_knowledge_approval, create_research_approval, execute_research,
    persist_discovery,
)

ROOT = Path(__file__).resolve().parent
DASHBOARD = ROOT / "darkmatter_dashboard.html"
TIMEOUT = (2.5, 8.0)
app = FastAPI(title="Buddy Dark Matter Core", version="1.0.0")
engine = DarkMatterEngine(min_sources=2)


class EvidenceInput(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=12000)
    source_uri: str = Field(min_length=8, max_length=2048, pattern=r"^https://")
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)


class DiscoveryRequest(BaseModel):
    evidence: list[EvidenceInput] = Field(min_length=1, max_length=100)


def _base_url(name: str) -> str:
    value = os.getenv(name, "").strip().rstrip("/")
    if not value:
        return ""
    parsed = urlparse(value)
    loopback = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if not parsed.netloc or (parsed.scheme != "https" and not loopback):
        raise ValueError(f"{name} must be HTTPS (HTTP is permitted only on loopback).")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(f"{name} must not contain credentials, query or fragment.")
    return value


def _get_json(base: str, path: str, token: str = "") -> dict[str, Any] | list[Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(
            base + path, headers=headers, timeout=TIMEOUT, verify=True,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise RuntimeError("Integration request failed; credentials were not logged.") from exc
    if 300 <= response.status_code < 400:
        raise RuntimeError("Integration returned a redirect; redirects are not followed.")
    if response.status_code >= 400:
        raise RuntimeError(f"Integration returned HTTP {response.status_code}.")
    payload = response.json()
    if not isinstance(payload, (dict, list)):
        raise RuntimeError("Integration returned an unsupported JSON response.")
    return payload


def _count(payload: dict[str, Any] | list[Any], *keys: str) -> int | None:
    if isinstance(payload, list):
        return len(payload)
    # Prefer an explicit server-side total over a possibly paginated page length.
    for key in keys:
        value = payload.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return len(value)
    return None


def _buddyeco_snapshot() -> dict[str, Any]:
    base = _base_url("BUDDY_ECO_API_URL")
    token = os.getenv("BUDDY_ECO_API_TOKEN", "").strip()
    if not base or not token:
        return {"status": "not_configured", "knowledge_records": None,
                "pending_review": None, "agents": None, "audit_events": None,
                "approvals": False}
    result: dict[str, Any] = {"status": "connected", "approvals": False}
    endpoints = {
        "agents": ("/v1/agents?limit=100", ("agents", "total")),
        "records": ("/v1/knowledge/records?limit=100", ("records", "items", "total")),
        "audit": ("/v1/knowledge/audit?limit=100", ("events", "items", "total")),
    }
    for key, (path, count_keys) in endpoints.items():
        try:
            data = _get_json(base, path, token)
            result[{"records": "knowledge_records", "audit": "audit_events"}.get(key, key)] = _count(data, *count_keys)
            if key == "records" and isinstance(data, dict):
                pending = data.get("pending_review")
                result["pending_review"] = pending if isinstance(pending, int) else None
        except (RuntimeError, ValueError) as exc:
            result[key + "_error"] = str(exc)
            result["status"] = "partially_connected"
    try:
        _get_json(base, "/v1/approvals?limit=1", token)
        result["approvals"] = True
    except (RuntimeError, ValueError):
        pass
    return result


def _boardroom_snapshot() -> dict[str, Any]:
    base = _base_url("BUDDY_BOARDROOM_API_URL")
    if not base:
        return {"status": "not_configured", "agents": None, "provider_mode": "unknown"}
    token = os.getenv("BUDDY_BOARDROOM_TOKEN", "").strip()
    try:
        health = _get_json(base, "/api/health", token)
        agents = _get_json(base, "/api/agents?limit=100", token)
        return {
            "status": "connected",
            "agents": _count(agents, "agents", "total"),
            "provider_mode": health.get("provider_mode", "unspecified")
                if isinstance(health, dict) else "unspecified",
            "external_models_connected": health.get("external_models_connected", False)
                if isinstance(health, dict) else False,
        }
    except (RuntimeError, ValueError) as exc:
        return {"status": "unavailable", "agents": None, "provider_mode": "unknown",
                "error": str(exc)}


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    if not DASHBOARD.is_file():
        raise HTTPException(status_code=500, detail="Dark Matter dashboard asset is missing.")
    return HTMLResponse(DASHBOARD.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "buddy-darkmatter-core",
        "version": "1.0.0",
        "discovery_mode": "local_candidate_analysis",
        "external_research_enabled": bool(os.getenv("BRAVE_SEARCH_API_KEY", "").strip()),
        "agent_execution_enabled": False,
        "research_execution_enabled": bool(
            os.getenv("BUDDY_ECO_API_URL", "").strip()
            and os.getenv("BUDDY_ECO_AGENT_TOKEN", "").strip()
            and os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
            and len(os.getenv("BUDDY_DARKMATTER_CONTROL_TOKEN", "").strip()) >= 32
        ),
        "knowledge_writes_enabled": bool(
            os.getenv("BUDDY_ECO_API_URL", "").strip()
            and os.getenv("BUDDY_ECO_AGENT_TOKEN", "").strip()
            and len(os.getenv("BUDDY_DARKMATTER_CONTROL_TOKEN", "").strip()) >= 32
        ),
        "knowledge_write_adapter_configured": bool(
            os.getenv("BUDDY_ECO_API_URL", "").strip()
            and os.getenv("BUDDY_ECO_AGENT_TOKEN", "").strip()
        ),
        "owner_approval_required": True,
    }


@app.get("/api/integrations")
def integrations() -> dict[str, Any]:
    notes = [
        "Integration status snapshots are read-only; governed research and ingestion routes use dedicated BuddyEco agent credentials.",
        "Research execution is available only after a one-time Owner approval and requires a dedicated BuddyEco agent identity.",
        "Knowledge ingestion requires a second Owner approval; Boardroom publishing requires an explicitly configured HTTPS endpoint.",
    ]
    try:
        eco = _buddyeco_snapshot()
    except ValueError as exc:
        eco = {"status": "configuration_error", "error": str(exc)}
    try:
        boardroom = _boardroom_snapshot()
    except ValueError as exc:
        boardroom = {"status": "configuration_error", "error": str(exc)}
    return {"buddyeco": eco, "boardroom": boardroom, "notes": notes}


@app.post("/api/discover")
def discover(payload: DiscoveryRequest) -> dict[str, Any]:
    try:
        evidence = [
            Evidence(item.evidence_id, item.text, item.source_uri, item.confidence)
            for item in payload.evidence
        ]
        patterns = engine.analyze(evidence)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "evidence_count": len(evidence),
        "source_count": len({item.source_uri for item in evidence}),
        "patterns": [
            {
                "term": item.term,
                "evidence_ids": list(item.evidence_ids),
                "source_uris": list(item.source_uris),
                "confidence": item.confidence,
                "status": item.status,
            }
            for item in patterns
        ],
        "trust_notice": "Candidate patterns only; not verified facts or causal relationships.",
    }


class ResearchPlanInput(BaseModel):
    task_id: str = Field(min_length=1, max_length=120)
    agent_profile_id: str = Field(min_length=1, max_length=120)
    queries: list[str] = Field(min_length=1, max_length=3)


class ResearchExecuteInput(ResearchPlanInput):
    approval_id: str = Field(min_length=1, max_length=36)


class ResearchEvidenceInput(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=120)
    source_uri: str = Field(min_length=8, max_length=2048)
    source_title: str = Field(default="", max_length=240)
    excerpt: str = Field(default="", max_length=8000)
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    captured_at: str = Field(min_length=10, max_length=64)
    agent_profile_id: str = Field(min_length=1, max_length=120)
    confidence: float = Field(default=0.5, ge=0, le=1)


class KnowledgeApprovalInput(BaseModel):
    task_id: str = Field(min_length=1, max_length=120)
    term: str = Field(min_length=1, max_length=240)
    evidence: list[ResearchEvidenceInput] = Field(min_length=2, max_length=15)
    confidence: float = Field(ge=0, le=1)


class KnowledgePersistInput(KnowledgeApprovalInput):
    approval_id: str = Field(min_length=1, max_length=36)


class BoardroomPublishInput(KnowledgeApprovalInput):
    knowledge_record_id: str = Field(min_length=1, max_length=120)
    specialist_synthesis: str | None = Field(default=None, max_length=6000)


def _require_control_token(token: str | None) -> None:
    expected = os.getenv("BUDDY_DARKMATTER_CONTROL_TOKEN", "").strip()
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="DarkMatter control authentication is not configured.")
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="A valid DarkMatter control token is required.")


def _pipeline_client() -> BuddyEcoClient:
    try:
        return BuddyEcoClient(
            os.getenv("BUDDY_ECO_API_URL", ""),
            os.getenv("BUDDY_ECO_AGENT_TOKEN", ""),
        )
    except PipelineError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _research_evidence(items: list[ResearchEvidenceInput]) -> list[ResearchEvidence]:
    return [ResearchEvidence(**item.model_dump()) for item in items]


@app.get("/api/research/status")
def research_status() -> dict[str, Any]:
    return {
        "buddyeco_agent_identity_configured": bool(os.getenv("BUDDY_ECO_AGENT_TOKEN", "").strip()),
        "brave_search_configured": bool(os.getenv("BRAVE_SEARCH_API_KEY", "").strip()),
        "boardroom_recommendation_endpoint_configured": bool(os.getenv("BUDDY_BOARDROOM_RECOMMENDATION_URL", "").strip()),
        "specialist_synthesis_configured": bool(os.getenv("OPENAI_API_KEY", "").strip() and os.getenv("BUDDY_RESEARCH_SPECIALIST_MODEL", "").strip()),
        "owner_approval_required_for_research": True,
        "second_owner_approval_required_for_knowledge_ingestion": True,
        "limits": {"queries_per_task": 3, "results_per_query": 5, "timeout_seconds": 8, "automatic_retries": 0},
        "live_provider_verified": False,
    }


@app.post("/api/research/plan")
def research_plan(
    payload: ResearchPlanInput,
    control_token: str | None = Header(default=None, alias="X-Buddy-Control-Token"),
) -> dict[str, Any]:
    _require_control_token(control_token)
    try:
        return create_research_approval(
            _pipeline_client(), task_id=payload.task_id,
            agent_id=payload.agent_profile_id, queries=payload.queries,
        )
    except PipelineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/research/execute")
def research_execute(
    payload: ResearchExecuteInput,
    control_token: str | None = Header(default=None, alias="X-Buddy-Control-Token"),
) -> dict[str, Any]:
    _require_control_token(control_token)
    try:
        client = _pipeline_client()
        provider = BraveSearchProvider(os.getenv("BRAVE_SEARCH_API_KEY", ""))
        evidence = execute_research(
            client, provider, task_id=payload.task_id,
            agent_id=payload.agent_profile_id, approval_id=payload.approval_id,
            queries=payload.queries,
        )
        specialist_synthesis = None
        specialist_error = None
        try:
            specialist_synthesis = synthesize_evidence(
                client, task_id=payload.task_id, agent_id=payload.agent_profile_id,
                evidence=evidence,
            )
        except PipelineError as exc:
            specialist_error = str(exc)
        patterns = engine.analyze([
            Evidence(item.evidence_id, item.source_title + " " + item.excerpt,
                     item.source_uri, item.confidence)
            for item in evidence
        ])
        return {
            "task_id": payload.task_id,
            "agent_profile_id": payload.agent_profile_id,
            "evidence": [item.as_dict() for item in evidence],
            "specialist_synthesis": specialist_synthesis,
            "specialist_error": specialist_error,
            "patterns": [
                {"term": item.term, "evidence_ids": list(item.evidence_ids),
                 "source_uris": list(item.source_uris), "confidence": item.confidence,
                 "status": item.status}
                for item in patterns
            ],
            "trust_notice": "Research results are source-attributed candidates; all claims remain UNVERIFIED.",
        }
    except PipelineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/research/knowledge-approval")
def research_knowledge_approval(
    payload: KnowledgeApprovalInput,
    control_token: str | None = Header(default=None, alias="X-Buddy-Control-Token"),
) -> dict[str, Any]:
    _require_control_token(control_token)
    try:
        return create_knowledge_approval(
            _pipeline_client(), task_id=payload.task_id, term=payload.term,
            evidence=_research_evidence(payload.evidence), confidence=payload.confidence,
        )
    except PipelineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/research/persist")
def research_persist(
    payload: KnowledgePersistInput,
    control_token: str | None = Header(default=None, alias="X-Buddy-Control-Token"),
) -> dict[str, Any]:
    _require_control_token(control_token)
    try:
        return persist_discovery(
            _pipeline_client(), task_id=payload.task_id,
            approval_id=payload.approval_id, term=payload.term,
            evidence=_research_evidence(payload.evidence), confidence=payload.confidence,
        )
    except PipelineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/research/boardroom")
def research_boardroom(
    payload: BoardroomPublishInput,
    control_token: str | None = Header(default=None, alias="X-Buddy-Control-Token"),
) -> dict[str, Any]:
    _require_control_token(control_token)
    endpoint = os.getenv("BUDDY_BOARDROOM_RECOMMENDATION_URL", "").strip()
    token = os.getenv("BUDDY_BOARDROOM_RECOMMENDATION_TOKEN", "").strip()
    try:
        sink = BoardroomRecommendationClient(endpoint, token)
        recommendation = boardroom_recommendation_payload(
            task_id=payload.task_id, term=payload.term,
            evidence=_research_evidence(payload.evidence), confidence=payload.confidence,
            knowledge_record_id=payload.knowledge_record_id,
            specialist_synthesis=payload.specialist_synthesis,
        )
        return {"published": True, "result": sink.publish(recommendation)}
    except PipelineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
