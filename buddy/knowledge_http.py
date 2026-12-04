"""Explicit HTTP sink for the BuddyEco Knowledge Core DarkMatter endpoint.

This adapter performs no work at import time. A host application must
instantiate it with a configured URL and short-lived owner/admin bearer token,
then explicitly call KnowledgeCoreBridge.publish().
"""
from __future__ import annotations

import os
from urllib.parse import urlparse

import requests


class KnowledgeCoreHTTPError(RuntimeError):
    """A bounded Knowledge Core HTTP request failed."""


class HttpKnowledgeSink:
    def __init__(
        self,
        *,
        base_url: str,
        bearer_token: str,
        timeout: tuple[float, float] = (3.0, 10.0),
    ) -> None:
        parsed = urlparse(base_url.strip())
        local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme != "https" and not local_http:
            raise ValueError("Knowledge Core URL must use HTTPS (HTTP is allowed only for loopback development).")
        if not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Knowledge Core URL must be an absolute base URL without credentials, query, or fragment.")
        if not bearer_token.strip():
            raise ValueError("A Knowledge Core bearer token is required.")
        if timeout[0] <= 0 or timeout[1] <= 0:
            raise ValueError("HTTP timeouts must be positive.")
        self._endpoint = base_url.rstrip("/") + "/v1/knowledge/darkmatter"
        self._bearer_token = bearer_token.strip()
        self._timeout = timeout

    @classmethod
    def from_env(cls) -> "HttpKnowledgeSink":
        return cls(
            base_url=os.getenv("BUDDY_KNOWLEDGE_CORE_URL", ""),
            bearer_token=os.getenv("BUDDY_KNOWLEDGE_CORE_TOKEN", ""),
        )

    def ingest_discovery(
        self,
        record: dict[str, object],
        *,
        idempotency_key: str,
    ) -> str:
        if record.get("record_type") != "darkmatter_discovery":
            raise ValueError("Only darkmatter_discovery records are supported.")
        review = record.get("review")
        if not isinstance(review, dict) or review.get("approved") is not True:
            raise PermissionError("Explicit human review approval is required.")
        if not idempotency_key.strip():
            raise ValueError("An idempotency key is required.")

        try:
            response = requests.post(
                self._endpoint,
                json=record,
                headers={
                    "Authorization": f"Bearer {self._bearer_token}",
                    "Idempotency-Key": idempotency_key,
                    "Accept": "application/json",
                },
                timeout=self._timeout,
                verify=True,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise KnowledgeCoreHTTPError("Knowledge Core request failed; credentials and payload were not logged.") from exc

        if 300 <= response.status_code < 400:
            raise KnowledgeCoreHTTPError("Knowledge Core returned a redirect; redirects are not followed.")
        if not 200 <= response.status_code < 300:
            raise KnowledgeCoreHTTPError(f"Knowledge Core rejected the submission with HTTP {response.status_code}.")

        try:
            payload = response.json()
            record_id = payload["record"]["id"]
        except (ValueError, KeyError, TypeError) as exc:
            raise KnowledgeCoreHTTPError("Knowledge Core returned an invalid response payload.") from exc
        if not isinstance(record_id, str) or not record_id.strip():
            raise KnowledgeCoreHTTPError("Knowledge Core returned an empty record ID.")
        return record_id
