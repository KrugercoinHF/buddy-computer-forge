"""Approval-gated adapter from DarkMatter discoveries into Buddy Knowledge Core.

The Knowledge Core service is deliberately represented by a small port. No
network client or endpoint is assumed; the host application supplies a
reviewed sink implementation when one exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from datetime import datetime
from typing import Protocol, runtime_checkable
from urllib.parse import urlparse


@runtime_checkable
class KnowledgeSink(Protocol):
    """Minimal contract required from a Knowledge Core ingestion adapter."""

    def ingest_discovery(
        self, record: dict[str, object], *, idempotency_key: str
    ) -> str:
        """Persist a reviewed discovery and return its Knowledge Core record ID."""
        ...


@dataclass(frozen=True)
class ReviewedDiscovery:
    """A candidate explicitly reviewed and approved for knowledge ingestion."""

    term: str
    evidence_ids: tuple[str, ...]
    source_uris: tuple[str, ...]
    confidence: float
    reviewer: str
    reviewed_at: str
    approved: bool = False

    def validate(self) -> None:
        if not self.term.strip():
            raise ValueError("term must not be empty")
        if len(self.evidence_ids) < 2 or len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("at least two unique evidence IDs are required")
        if len(self.source_uris) < 2 or len(set(self.source_uris)) != len(self.source_uris):
            raise ValueError("at least two distinct source URLs are required")
        if len(self.evidence_ids) != len(self.source_uris):
            raise ValueError("each evidence ID must map to exactly one source URL")
        for source_uri in self.source_uris:
            parsed = urlparse(source_uri)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("each source URL must be an absolute HTTP(S) URL")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if not self.reviewer.strip():
            raise ValueError("reviewer is required")
        if not self.reviewed_at.strip():
            raise ValueError("reviewed_at is required")
        try:
            reviewed_at = datetime.fromisoformat(self.reviewed_at.replace("Z", "+00:00"))
            if reviewed_at.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            raise ValueError("reviewed_at must be a timezone-aware ISO 8601 timestamp") from exc
        if not self.approved:
            raise PermissionError("human approval is required before Knowledge Core ingestion")

    def as_record(self) -> dict[str, object]:
        self.validate()
        return {
            "record_type": "darkmatter_discovery",
            "status": "human_reviewed",
            "term": self.term.strip(),
            "evidence_ids": list(self.evidence_ids),
            "source_uris": list(self.source_uris),
            "confidence": self.confidence,
            "review": {
                "approved": True,
                "reviewer": self.reviewer.strip(),
                "reviewed_at": self.reviewed_at.strip(),
            },
        }


class KnowledgeCoreBridge:
    """Publish only explicitly approved discoveries to an injected sink."""

    def __init__(self, sink: KnowledgeSink) -> None:
        if not isinstance(sink, KnowledgeSink):
            raise TypeError("sink must implement ingest_discovery(record, idempotency_key=...)")
        self._sink = sink

    @staticmethod
    def idempotency_key(record: dict[str, object]) -> str:
        canonical = json.dumps(record, sort_keys=True, separators=(",", ":"))
        return "darkmatter-" + sha256(canonical.encode("utf-8")).hexdigest()

    def publish(self, discovery: ReviewedDiscovery) -> dict[str, str]:
        record = discovery.as_record()
        key = self.idempotency_key(record)
        record_id = self._sink.ingest_discovery(record, idempotency_key=key)
        if not isinstance(record_id, str) or not record_id.strip():
            raise RuntimeError("Knowledge Core sink returned an empty record ID")
        return {"record_id": record_id, "idempotency_key": key, "status": "published"}
