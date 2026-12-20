import pytest

from buddy.knowledge_bridge import KnowledgeCoreBridge, ReviewedDiscovery


class FakeKnowledgeCore:
    def __init__(self):
        self.records = {}

    def ingest_discovery(self, record, *, idempotency_key):
        self.records.setdefault(idempotency_key, record)
        return "kc-" + idempotency_key[-12:]


def reviewed(**overrides):
    values = {
        "term": "Warrenvale",
        "evidence_ids": ("source-a", "source-b"),
        "source_uris": ("https://example.org/a", "https://example.org/b"),
        "confidence": 0.82,
        "reviewer": "owner",
        "reviewed_at": "2026-12-02T21:00:00+02:00",
        "approved": True,
    }
    values.update(overrides)
    return ReviewedDiscovery(**values)


def test_unapproved_discovery_cannot_be_published():
    sink = FakeKnowledgeCore()
    bridge = KnowledgeCoreBridge(sink)
    with pytest.raises(PermissionError, match="human approval"):
        bridge.publish(reviewed(approved=False))
    assert sink.records == {}


def test_approved_discovery_preserves_provenance_and_review():
    sink = FakeKnowledgeCore()
    result = KnowledgeCoreBridge(sink).publish(reviewed())
    record = next(iter(sink.records.values()))
    assert result["status"] == "published"
    assert record["record_type"] == "darkmatter_discovery"
    assert record["source_uris"] == ["https://example.org/a", "https://example.org/b"]
    assert record["review"]["reviewer"] == "owner"
    assert record["review"]["approved"] is True


def test_idempotency_key_is_stable_for_same_reviewed_record():
    bridge = KnowledgeCoreBridge(FakeKnowledgeCore())
    first = bridge.publish(reviewed())
    second = bridge.publish(reviewed())
    assert first["idempotency_key"] == second["idempotency_key"]


def test_rejects_insufficient_provenance():
    with pytest.raises(ValueError, match="two distinct source"):
        reviewed(source_uris=("https://example.org/a", "https://example.org/a")).as_record()


@pytest.mark.parametrize("source_uri", ["file:///tmp/private.txt", "ftp://example.org/a", "not-a-url"])
def test_rejects_non_http_source_urls(source_uri):
    with pytest.raises(ValueError, match="absolute HTTP"):
        reviewed(source_uris=("https://example.org/a", source_uri)).as_record()


def test_rejects_missing_reviewer():
    with pytest.raises(ValueError, match="reviewer"):
        reviewed(reviewer=" ").as_record()


def test_sink_must_implement_contract():
    with pytest.raises(TypeError, match="implement ingest_discovery"):
        KnowledgeCoreBridge(object())



def test_rejects_mismatched_evidence_ids_and_source_urls():
    with pytest.raises(ValueError, match="each evidence ID"):
        reviewed(source_uris=("https://example.org/a", "https://example.org/b", "https://example.org/c")).as_record()


def test_rejects_review_timestamp_without_timezone():
    with pytest.raises(ValueError, match="timezone-aware ISO 8601"):
        reviewed(reviewed_at="2026-12-02T21:00:00").as_record()
