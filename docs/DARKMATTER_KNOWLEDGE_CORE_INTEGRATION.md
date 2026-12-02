# DarkMatter ↔ Buddy Knowledge Core integration

## Integration boundary

The Forge repository currently has no concrete Knowledge Core HTTP client or
published ingestion endpoint. This integration therefore implements a typed
port (KnowledgeSink) rather than guessing a URL, authentication scheme, or
remote data contract.

The host application may inject a reviewed Knowledge Core adapter implementing:

    ingest_discovery(record: dict, *, idempotency_key: str) -> str

## Approval and provenance

- DarkMatter's local engine only produces candidate patterns.
- A caller must construct a ReviewedDiscovery with explicit approval,
  reviewer identity, review timestamp, at least two unique evidence IDs,
  and at least two distinct HTTP(S) source URLs.
- KnowledgeCoreBridge.publish() rejects unapproved or incomplete records.
- The record preserves source URLs, evidence IDs, confidence and review metadata.
- A deterministic SHA-256 idempotency key is supplied to the sink. The sink
  must enforce that key atomically to prevent duplicate records.
- No network calls, provider calls, background jobs, or autonomous publishing
  are performed by this package.

## Example

    from buddy.knowledge_bridge import KnowledgeCoreBridge, ReviewedDiscovery

    bridge = KnowledgeCoreBridge(knowledge_core_adapter)
    result = bridge.publish(ReviewedDiscovery(
        term="Warrenvale",
        evidence_ids=("archive-1", "interview-2"),
        source_uris=("https://example.org/archive", "https://example.org/interview"),
        confidence=0.82,
        reviewer="owner",
        reviewed_at="2026-12-02T21:00:00+02:00",
        approved=True,
    ))

Do not set approved=True from an automated model decision. It represents an
explicit human review outcome. Do not pass personal, confidential, or regulated
data unless the Knowledge Core's data policy and access controls permit it.

## Release gate

A concrete live connector remains blocked until the Knowledge Core owner
provides its supported endpoint/SDK, authentication method, schema, retention
policy and deployment environment. The adapter contract and local tests can
be reviewed independently in the meantime.
