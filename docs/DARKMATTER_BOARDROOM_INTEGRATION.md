# DarkMatter → Buddy AI Boardroom live recommendation contract

This service adds a separate evidence-backed recommendation path. The existing `/api/meetings` lifecycle remains explicitly simulation-only; its deterministic contributions are not live provider reasoning.

## Service credentials

Configure on the Boardroom server:

- `BOARDROOM_DARKMATTER_INGESTION_TOKEN`: independent random service credential of at least 32 characters. Used only by the DarkMatter service to submit persisted Knowledge Core recommendations.
- `BOARDROOM_OWNER_TOKEN`: separate Owner credential for live deliberation and approve/reject decisions.
- `BOARDROOM_LIVE_PROVIDER=true`: explicit opt-in to one external model request per Owner-triggered deliberation.
- `BOARDROOM_PROVIDER_API_KEY`: provider credential.
- `BOARDROOM_PROVIDER_MODEL`: explicit model identifier; optional default is provided by the adapter.
- `BOARDROOM_PROVIDER_BASE_URL`: HTTPS OpenAI-compatible base URL; HTTP is accepted only for loopback development.
- `BOARDROOM_PROVIDER_TIMEOUT`: bounded from 1 to 90 seconds.

Configure on DarkMatter/Forge:

- `BUDDY_BOARDROOM_RECOMMENDATION_URL`: exact HTTPS URL ending in `/api/recommendations`.
- `BUDDY_BOARDROOM_RECOMMENDATION_TOKEN`: same value as the Boardroom ingestion service credential.

Never reuse the BuddyEco Owner token as the DarkMatter agent token or Boardroom service token. Never expose server credentials in browser code.

## API lifecycle

1. DarkMatter submits to `POST /api/recommendations` using the service bearer token.
2. Boardroom validates unique evidence IDs and URLs, HTTPS source URIs, timezone-aware capture timestamps, profile attribution, and each source SHA-256. Task ID is idempotent: same payload returns the original record; changed payload returns HTTP 409.
3. Boardroom persists the real payload and an audit event. Status is `pending_boardroom_review`; no model is called at ingestion.
4. The Owner opens `/recommendations`, inspects the actual evidence and enters the Owner token in memory only.
5. The Owner explicitly invokes `POST /api/recommendations/{id}/deliberate`. This makes one bounded provider call only when the evidence package is at most 20,000 characters; oversized input is rejected before the provider call. Tools and execution are disabled. Provider response ID, model, usage, content, timestamp and analysis hash are persisted. The provider request is capped at 1,200 output tokens, 1 MB response size and the configured 1–90 second timeout.
6. The Owner explicitly approves or rejects through `POST /api/recommendations/{id}/decision`. The decision is recorded; execution remains `not_executed`.

## Trust boundary

- Source hashes are integrity checks over captured metadata, not proof that a publisher or claim is truthful.
- Evidence remains marked `UNVERIFIED`; a model response does not upgrade verification status.
- Live deliberation is not an agent vote, consensus, factual verification, or authorization.
- No recommendation can trigger repository writes, deployment, spending, computer control or other consequential actions.
- The legacy meeting simulator remains separately labeled `simulation_only`. Its P0 status is not reused as evidence of a live provider call.
- The Owner decision is final; no provider or agent can approve itself.

## Verification

Run `pytest -q tests/test_boardroom.py tests/test_boardroom_provider.py`. These are local unit/API tests only. A real Boardroom acceptance run must additionally use deployed HTTPS services, the actual DarkMatter service token, actual Boardroom Owner token, and a configured live provider. Retain the Boardroom recommendation ID, source hashes, provider response ID, usage, analysis hash and Owner decision audit record. Do not label the live path connected until those artifacts exist.
