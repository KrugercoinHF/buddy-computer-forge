"""DarkMatter: provenance-first local discovery for Buddy.

This module surfaces candidate relationships in supplied evidence. It does not
assert that a pattern is true, fetch external data, or execute actions.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import os
import re
from typing import Iterable
from urllib.parse import urlparse


_STOP_WORDS = {
    "about", "after", "again", "also", "among", "because", "been", "being",
    "between", "could", "does", "each", "from", "have", "into", "more",
    "most", "other", "over", "same", "some", "such", "than", "that",
    "their", "there", "these", "they", "this", "those", "through", "under",
    "very", "were", "what", "when", "where", "which", "while", "with",
    "would", "your", "the", "and", "for", "are", "was", "you", "not",
    "but", "can", "has", "had", "its", "our", "out", "who", "why",
}


@dataclass(frozen=True)
class Evidence:
    """A user-supplied evidence item with an auditable source reference."""

    evidence_id: str
    text: str
    source_uri: str
    confidence: float = 0.7

    def __post_init__(self) -> None:
        if not self.evidence_id.strip():
            raise ValueError("evidence_id must not be empty")
        if not self.text.strip():
            raise ValueError("evidence text must not be empty")
        parsed = urlparse(self.source_uri)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ValueError("source_uri must be an absolute http(s) URL")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")


@dataclass(frozen=True)
class CandidatePattern:
    """A reviewable pattern, never a verified factual conclusion."""

    term: str
    evidence_ids: tuple[str, ...]
    source_uris: tuple[str, ...]
    confidence: float
    status: str = "candidate_requires_human_review"


@dataclass(frozen=True)
class DarkMatterSettings:
    enabled: bool
    provider: str
    base_url: str
    api_key_configured: bool

    @classmethod
    def from_env(cls) -> "DarkMatterSettings":
        return cls(
            enabled=os.getenv("BUDDY_DARKMATTER_ENABLED", "0").strip() == "1",
            provider=os.getenv("BUDDY_DARKMATTER_PROVIDER", "local").strip().lower(),
            base_url=os.getenv("BUDDY_DARKMATTER_BASE_URL", "").strip(),
            api_key_configured=bool(os.getenv("BUDDY_DARKMATTER_API_KEY", "").strip()),
        )

    def public_status(self) -> dict[str, object]:
        provider_configured = bool(
            self.provider == "local"
            or (self.provider and self.base_url.startswith("https://") and self.api_key_configured)
        )
        return {
            "enabled": self.enabled,
            "mode": "local_candidate_discovery",
            "provider": self.provider,
            "provider_configured": provider_configured,
            "live_connection": False,
            "external_calls_enabled": False,
            "approval_required_for_external_actions": True,
        }


class DarkMatterEngine:
    """Extract repeated terms across independent sources for human review."""

    def __init__(self, min_sources: int = 2, min_term_length: int = 4) -> None:
        if min_sources < 2:
            raise ValueError("min_sources must be at least 2")
        if min_term_length < 2:
            raise ValueError("min_term_length must be at least 2")
        self.min_sources = min_sources
        self.min_term_length = min_term_length

    def analyze(self, evidence: Iterable[Evidence]) -> list[CandidatePattern]:
        items = list(evidence)
        ids = [item.evidence_id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("evidence_id values must be unique")

        by_term: dict[str, list[Evidence]] = defaultdict(list)
        for item in items:
            tokens = {
                token.lower()
                for token in re.findall(r"[A-Za-z][A-Za-z0-9'-]*", item.text)
                if len(token) >= self.min_term_length and token.lower() not in _STOP_WORDS
            }
            for token in tokens:
                by_term[token].append(item)

        patterns: list[CandidatePattern] = []
        for term, sources in by_term.items():
            if len(sources) < self.min_sources:
                continue
            distinct_uris = tuple(sorted({item.source_uri for item in sources}))
            if len(distinct_uris) < self.min_sources:
                continue
            evidence_ids = tuple(sorted(item.evidence_id for item in sources))
            average_quality = sum(item.confidence for item in sources) / len(sources)
            coverage = min(1.0, len(distinct_uris) / 4.0)
            score = round(average_quality * coverage, 3)
            patterns.append(
                CandidatePattern(
                    term=term,
                    evidence_ids=evidence_ids,
                    source_uris=distinct_uris,
                    confidence=score,
                )
            )
        return sorted(patterns, key=lambda item: (-item.confidence, item.term))

    @staticmethod
    def health() -> dict[str, object]:
        return DarkMatterSettings.from_env().public_status()
