"""Governed adapter for Qoder Cloud Agents.

No network calls occur at import time. Live dispatch is disabled unless the
owner explicitly enables it and supplies an existing Qoder Agent and
Environment. The adapter never creates reusable Qoder resources implicitly.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


class QoderConfigurationError(RuntimeError):
    """Qoder is not configured for live dispatch."""


class QoderApprovalError(PermissionError):
    """The dispatch grant is absent, expired, or out of scope."""


@dataclass(frozen=True)
class QoderDispatchApproval:
    workflow_id: str
    approval_id: str
    approved_by: str
    scope: str
    expires_at: datetime


@dataclass(frozen=True)
class QoderSettings:
    enabled: bool
    access_token: str | None
    environment_id: str | None
    agent_id: str | None
    base_url: str

    @classmethod
    def from_env(cls) -> "QoderSettings":
        return cls(
            enabled=os.getenv("BUDDY_QODER_ENABLED", "0") == "1",
            access_token=os.getenv("QODER_ACCESS_TOKEN") or os.getenv("QODER_PAT"),
            environment_id=os.getenv("QODER_ENVIRONMENT_ID"),
            agent_id=os.getenv("QODER_AGENT_ID"),
            base_url=os.getenv("QODER_MANAGED_BASE_URL", "https://api.qoder.com/api/v1/cloud"),
        )

    def readiness(self) -> dict[str, Any]:
        missing = []
        if not self.access_token:
            missing.append("QODER_ACCESS_TOKEN")
        if not self.environment_id:
            missing.append("QODER_ENVIRONMENT_ID")
        if not self.agent_id:
            missing.append("QODER_AGENT_ID")
        return {
            "provider": "qoder_cloud_agents",
            "enabled": self.enabled,
            "configured": not missing,
            "ready": self.enabled and not missing,
            "missing_configuration": missing,
            "base_url": self.base_url,
            "dispatch_enabled": self.enabled and not missing,
            "resource_creation": "disabled; use pre-created Agent and Environment",
        }


class QoderCloudAdapter:
    """Small, injectable adapter around the official qca Managed client."""

    def __init__(self, settings: QoderSettings | None = None, client_factory=None):
        self.settings = settings or QoderSettings.from_env()
        self._client_factory = client_factory

    def _client(self):
        if not self.settings.enabled:
            raise QoderConfigurationError("Qoder dispatch is disabled")
        if not self.settings.access_token or not self.settings.agent_id or not self.settings.environment_id:
            raise QoderConfigurationError("Qoder credentials, Agent ID and Environment ID are required")
        if self._client_factory:
            return self._client_factory(self.settings)
        try:
            from qca import Managed
        except ImportError as exc:
            raise QoderConfigurationError(
                "Install the optional dependency with: pip install '.[qoder-cloud]'"
            ) from exc
        return Managed(
            pat=self.settings.access_token,
            base_url=self.settings.base_url,
            max_retries=0,
        )

    @staticmethod
    def _validate_approval(workflow_id: str, approval: QoderDispatchApproval | None) -> None:
        if approval is None:
            raise QoderApprovalError("an explicit Owner dispatch approval is required")
        if approval.workflow_id != workflow_id or approval.scope != "qoder.session.create_and_message":
            raise QoderApprovalError("approval does not match this workflow and dispatch scope")
        if approval.approved_by != "owner" or not approval.approval_id.strip():
            raise QoderApprovalError("approval must be attributable to the authenticated Owner")
        if approval.expires_at.tzinfo is None or approval.expires_at <= datetime.now(timezone.utc):
            raise QoderApprovalError("approval is expired or has an invalid timezone")

    def dispatch(
        self,
        *,
        workflow_id: str,
        task_prompt: str,
        approval: QoderDispatchApproval | None,
    ) -> dict[str, Any]:
        """Create one session and submit one task after validating scoped approval."""
        self._validate_approval(workflow_id, approval)
        prompt = task_prompt.strip()
        if not prompt or len(prompt) > 12000:
            raise ValueError("task_prompt must contain 1 to 12,000 characters")

        client = self._client()
        manager = client if hasattr(client, "__enter__") else None
        try:
            active = manager.__enter__() if manager else client
            session = active.sessions.create(
                agent=self.settings.agent_id,
                environment_id=self.settings.environment_id,
            )
            active.sessions.events.send(
                session.id,
                events=[{
                    "type": "user.message",
                    "content": [{"type": "text", "text": prompt}],
                }],
            )
            return {
                "provider": "qoder_cloud_agents",
                "workflow_id": workflow_id,
                "approval_id": approval.approval_id,
                "session_id": session.id,
                "agent_id": self.settings.agent_id,
                "environment_id": self.settings.environment_id,
                "state": "submitted",
                "execution_enabled": True,
            }
        finally:
            if manager:
                manager.__exit__(None, None, None)
            elif hasattr(client, "close"):
                client.close()
