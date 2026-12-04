"""Standalone Dark Matter Core workspace with read-only BuddyEco/Boardroom adapters.

Run on loopback only:
    uvicorn buddy.darkmatter_workspace:app --host 127.0.0.1 --port 8762

All external integrations are GET-only in v1. Knowledge ingestion, approval
decisions, provider inference and agent execution are deliberately not exposed.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .darkmatter import DarkMatterEngine, Evidence

ROOT = Path(__file__).resolve().parent
DASHBOARD = ROOT / "darkmatter_dashboard.html"
TIMEOUT = (2.5, 8.0)
app = FastAPI(title="Buddy Dark Matter Core", version="1.0.0")
engine = DarkMatterEngine(min_sources=2)


class EvidenceInput(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=12000)
    source_uri: str = Field(min_length=8, max_length=2048)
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
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return len(value)
        if isinstance(value, int):
            return value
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
                rows = data.get("records", data.get("items", []))
                if isinstance(rows, list):
                    result["pending_review"] = sum(
                        1 for row in rows if isinstance(row, dict)
                        and str(row.get("status", "")).upper() == "PENDING_REVIEW"
                    )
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
        "external_research_enabled": False,
        "agent_execution_enabled": False,
        "knowledge_writes_enabled": False,
        "owner_approval_required": True,
    }


@app.get("/api/integrations")
def integrations() -> dict[str, Any]:
    notes = [
        "BuddyEco and Boardroom adapters are read-only.",
        "DarkMatter discoveries remain candidates; source retrieval and provider inference are not enabled.",
        "Knowledge ingestion and owner decisions remain disabled in this dashboard release.",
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
