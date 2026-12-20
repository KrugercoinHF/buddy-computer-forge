# DarkMatter ↔ Buddy Knowledge Core integration

## Integration boundary

The Forge repository now has a typed port plus an explicit HTTP adapter.
BuddyEco publishes the reviewed endpoint contract at:

    POST /v1/knowledge/darkmatter
    Authorization: Bearer <owner-or-admin-token>
    Idempotency-Key: <deterministic-key>

The host application constructs `HttpKnowledgeSink` only when it is ready to
send a reviewed discovery. No connection is made at import time or in the
background.

## Approval and provenance

- DarkMatter's local engine only produces candidate patterns.
- A caller must construct a ReviewedDiscovery with explicit approval,
  reviewer identity, review timestamp, at least two unique evidence IDs,
  and at least two distinct HTTP(S) source URLs.
- KnowledgeCoreBridge.publish() rejects unapproved or incomplete records.
- The record preserves source URLs, evidence IDs, confidence and review metadata.
- A deterministic SHA-256 idempotency key is supplied to the sink. BuddyEco
  enforces the key within the authenticated owner's scope.
- The HTTP adapter requires HTTPS (HTTP only for loopback development), uses
  certificate verification, bounded connect/read timeouts, and does not follow
  redirects. It never logs credentials or response bodies.
- The adapter does not run automatically. A host application must explicitly
  instantiate it with `BUDDY_KNOWLEDGE_CORE_URL` and
  `BUDDY_KNOWLEDGE_CORE_TOKEN`, then explicitly call publish().

## Explicit HTTP adapter

Configure these environment variables only in the host's secret/configuration
system; never commit a token:

- `BUDDY_KNOWLEDGE_CORE_URL`: HTTPS base URL for BuddyEco (loopback HTTP is
  allowed only for local development).
- `BUDDY_KNOWLEDGE_CORE_TOKEN`: short-lived owner/admin bearer token.

Example:

    from buddy.knowledge_bridge import KnowledgeCoreBridge, ReviewedDiscovery
    from buddy.knowledge_http import HttpKnowledgeSink

    sink = HttpKnowledgeSink.from_env()
    bridge = KnowledgeCoreBridge(sink)
    result = bridge.publish(reviewed_discovery)

This code performs an HTTP submission only when `publish()` is explicitly
called. BuddyEco stores the submission as `PENDING_REVIEW`; a second, separate
Buddy Knowledge Core Owner decision is required before retrieval. The upstream
DarkMatter review does not bypass that gate.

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
