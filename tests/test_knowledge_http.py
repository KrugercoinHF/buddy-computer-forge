import pytest

from buddy.knowledge_http import HttpKnowledgeSink, KnowledgeCoreHTTPError


class FakeResponse:
    def __init__(self, status_code=201, payload=None):
        self.status_code = status_code
        self._payload = payload or {"record": {"id": "knowledge-record-123"}}

    def json(self):
        return self._payload


def reviewed_record():
    return {
        "record_type": "darkmatter_discovery",
        "status": "human_reviewed",
        "term": "Warrenvale",
        "evidence_ids": ["archive-1", "interview-2"],
        "source_uris": ["https://example.org/archive", "https://example.org/interview"],
        "confidence": 0.82,
        "review": {
            "approved": True,
            "reviewer": "owner",
            "reviewed_at": "2026-12-02T21:00:00+02:00",
        },
    }


def test_http_sink_posts_to_documented_endpoint_with_tls_and_idempotency(monkeypatch):
    calls = {}

    def fake_post(url, **kwargs):
        calls["url"] = url
        calls.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("buddy.knowledge_http.requests.post", fake_post)
    sink = HttpKnowledgeSink(base_url="https://knowledge.example.org", bearer_token="test-owner-token")
    result = sink.ingest_discovery(reviewed_record(), idempotency_key="darkmatter-test-idempotency-001")

    assert result == "knowledge-record-123"
    assert calls["url"] == "https://knowledge.example.org/v1/knowledge/darkmatter"
    assert calls["headers"]["Authorization"] == "Bearer test-owner-token"
    assert calls["headers"]["Idempotency-Key"] == "darkmatter-test-idempotency-001"
    assert calls["verify"] is True
    assert calls["allow_redirects"] is False
    assert calls["timeout"] == (3.0, 10.0)


def test_http_sink_rejects_plain_http_except_loopback():
    with pytest.raises(ValueError, match="HTTPS"):
        HttpKnowledgeSink(base_url="http://knowledge.example.org", bearer_token="token")
    assert HttpKnowledgeSink(base_url="http://127.0.0.1:8000", bearer_token="token")


def test_http_sink_rejects_missing_token_and_unsafe_url():
    with pytest.raises(ValueError, match="bearer token"):
        HttpKnowledgeSink(base_url="https://knowledge.example.org", bearer_token=" ")
    with pytest.raises(ValueError, match="absolute base URL"):
        HttpKnowledgeSink(base_url="https://user:pass@knowledge.example.org", bearer_token="token")


def test_http_sink_refuses_unreviewed_payload_before_network(monkeypatch):
    def unexpected_post(*args, **kwargs):
        raise AssertionError("network must not be called")

    monkeypatch.setattr("buddy.knowledge_http.requests.post", unexpected_post)
    sink = HttpKnowledgeSink(base_url="https://knowledge.example.org", bearer_token="token")
    payload = reviewed_record()
    payload["review"]["approved"] = False
    with pytest.raises(PermissionError, match="human review"):
        sink.ingest_discovery(payload, idempotency_key="darkmatter-test-idempotency-002")


def test_http_sink_does_not_follow_redirects(monkeypatch):
    monkeypatch.setattr("buddy.knowledge_http.requests.post", lambda *args, **kwargs: FakeResponse(status_code=302))
    sink = HttpKnowledgeSink(base_url="https://knowledge.example.org", bearer_token="token")
    with pytest.raises(KnowledgeCoreHTTPError, match="redirect"):
        sink.ingest_discovery(reviewed_record(), idempotency_key="darkmatter-test-idempotency-003")


def test_http_sink_rejects_non_success_response_without_leaking_body(monkeypatch):
    class ErrorResponse(FakeResponse):
        def __init__(self):
            super().__init__(status_code=403)
            self.text = "private provider token should not appear"

    monkeypatch.setattr("buddy.knowledge_http.requests.post", lambda *args, **kwargs: ErrorResponse())
    sink = HttpKnowledgeSink(base_url="https://knowledge.example.org", bearer_token="token")
    with pytest.raises(KnowledgeCoreHTTPError, match="HTTP 403") as exc:
        sink.ingest_discovery(reviewed_record(), idempotency_key="darkmatter-test-idempotency-004")
    assert "private provider token" not in str(exc.value)
