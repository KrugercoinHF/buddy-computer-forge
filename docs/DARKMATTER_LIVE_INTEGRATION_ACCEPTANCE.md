# DarkMatter live BuddyEco integration acceptance

This is a real-service acceptance runner, not a mocked CI test. It does not create Owner decisions, approve requests, or claim a live pass unless the actual BuddyEco service and configured research provider respond.

## Required configuration

Set these variables only in a private operator environment; never commit them or print their values:

- `BUDDY_ECO_API_URL`: HTTPS URL of the deployed BuddyEco staging API.
- `BUDDY_ECO_AGENT_TOKEN`: token for a dedicated `role=agent` user with a one-to-one `agent_profile_id` binding to an Owner-approved registry profile.
- `BRAVE_SEARCH_API_KEY`: live Brave Search credential.
- `BUDDY_ECO_OWNER_TOKEN`: separate active Owner token, used only for read-back verification.
- Optional pair: `OPENAI_API_KEY` and `BUDDY_RESEARCH_SPECIALIST_MODEL` for one bounded live specialist synthesis call.
- `BUDDY_BOARDROOM_RECOMMENDATION_URL`: deployed Boardroom HTTPS URL ending in `/api/recommendations`.
- `BUDDY_BOARDROOM_RECOMMENDATION_TOKEN`: dedicated service credential matching Boardroom's `BOARDROOM_DARKMATTER_INGESTION_TOKEN`.
- `BOARDROOM_API_URL`: Boardroom API base URL for Owner-authenticated read-back.
- `BOARDROOM_OWNER_TOKEN`: separate Boardroom Owner token for read-back verification; never used as a service token.

Do not use the Founder/Owner token as the agent token. The Owner token is never passed to research or ingestion requests.

## Run sequence

Run from the repository root after installing the project's Python dependencies.

### 1. Request research approval

```bash
python scripts/live_darkmatter_integration.py plan \
  --task-id dm-live-acceptance-001 \
  --agent-profile-id YOUR_APPROVED_AGENT_PROFILE_ID \
  --queries "first bounded research question" "second bounded research question" \
  --output artifacts/dm-plan.json
```

The script calls the live BuddyEco API using the dedicated agent identity and creates a `RESEARCH_EXECUTION` approval request.

**Stop here.** An active Owner must inspect and approve that exact request in BuddyEco. The runner cannot approve it.

### 2. Execute approved live research

```bash
python scripts/live_darkmatter_integration.py execute \
  --plan-file artifacts/dm-plan.json \
  --approval-id YOUR_OWNER_APPROVED_RESEARCH_REQUEST_ID \
  --output artifacts/dm-evidence.json
```

This consumes the one-time grant before the first Brave Search request, captures real provider results, source hashes, UTC timestamps and agent attribution, and optionally invokes the explicitly configured specialist model. Evidence remains unverified.

### 3. Request separate ingestion approval

```bash
python scripts/live_darkmatter_integration.py ingest-plan \
  --task-id dm-live-acceptance-001 \
  --term "candidate discovery title" \
  --evidence-file artifacts/dm-evidence.json \
  --output artifacts/dm-ingestion-plan.json
```

**Stop again.** An active Owner must review and approve the separate `KNOWLEDGE_INGESTION` request.

### 4. Persist only after the second Owner decision

```bash
python scripts/live_darkmatter_integration.py persist \
  --task-id dm-live-acceptance-001 \
  --term "candidate discovery title" \
  --approval-id YOUR_OWNER_APPROVED_INGESTION_REQUEST_ID \
  --evidence-file artifacts/dm-evidence.json \
  --output artifacts/dm-persisted-record.json
```

BuddyEco must return a real Knowledge Core record ID. The record is expected to remain `PENDING_REVIEW`; this is not final knowledge approval.

### 5. Verify through the Owner identity

```bash
python scripts/live_darkmatter_integration.py verify \
  --record-id THE_RETURNED_KNOWLEDGE_RECORD_ID
```

This calls `GET /v1/auth/me` and `GET /v1/knowledge/records/{id}` with the separate Owner token. It checks the returned record ID, Owner identity, `DARKMATTER` origin, `PENDING_REVIEW` status, evidence count, source hashes, timestamps and `UNVERIFIED` evidence status.

Only this final live read-back can report `live_integration_result: PASS`. A unit test, configured environment variable, HTTP health response or simulated Boardroom result is not a substitute.

## Acceptance evidence to retain

- BuddyEco deployment/version and API environment identifier.
- Research approval ID and Owner decision audit event.
- Provider request/response IDs where available; never credentials.
- Evidence IDs, source URIs, hashes, capture timestamps and agent profile ID.
- Knowledge ingestion approval ID and Owner decision audit event.
- Persisted Knowledge Core record ID and Owner read-back JSON.
- Exact Forge and BuddyEco commit SHAs used during the test.

## Failure and safety rules

- Any missing credential, wrong role/profile binding, non-HTTPS source, expired/replayed approval, provider error or failed assertion is a blocked/failed run, never a pass.
- No automatic Owner approval, no automatic Knowledge Core approval, no arbitrary agent execution, no deployment and no repository mutation.
- Keep generated evidence artifacts private; research excerpts may contain sensitive or licensed material.
- The script does not call the Boardroom. Boardroom delivery is a separate integration gate requiring a reviewed live write API contract and its own real-service acceptance test.


### 6. Publish the persisted candidate to the real Boardroom API

Only after BuddyEco returns the actual Knowledge Core record ID:

```bash
python scripts/live_darkmatter_integration.py boardroom \
  --task-id dm-live-acceptance-001 \
  --term "candidate discovery title" \
  --knowledge-record-id THE_RETURNED_KNOWLEDGE_RECORD_ID \
  --evidence-file artifacts/dm-evidence.json \
  --output artifacts/dm-boardroom-record.json
```

This submits the exact provenance-bearing payload to the configured Boardroom `POST /api/recommendations` endpoint. It does not invoke a model or approve anything.

### 7. Verify the real Boardroom record and audit event

```bash
python scripts/live_darkmatter_integration.py verify-boardroom \
  --recommendation-id THE_RETURNED_BOARDROOM_RECOMMENDATION_ID
```

This uses the separate Boardroom Owner token to read the recommendation and its audit trail. Only a successful live read-back can report `live_boardroom_ingestion_result: PASS`.

Then open the deployed Boardroom `/recommendations` page. The Owner inspects the evidence and explicitly triggers one live provider deliberation. The provider response ID, model, usage and analysis hash must be retained. The Owner then separately approves or rejects. The legacy simulated meeting workflow is not involved.
