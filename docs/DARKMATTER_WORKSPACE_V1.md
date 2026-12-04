# Buddy Dark Matter Core v1.0 — workspace

## Run locally

From the repository root:

```bash
python -m pip install -e '.[test]'
uvicorn buddy.darkmatter_workspace:app --host 127.0.0.1 --port 8762
```

Open http://127.0.0.1:8762/. Keep this service bound to loopback. Do not expose it to a network without a separate authentication, CSRF, rate-limit, TLS and security review.

## Optional read-only integrations

Set these in the local process environment (never commit credentials):

- `BUDDY_ECO_API_URL`: BuddyEco Agency API base URL, e.g. `http://127.0.0.1:8000` for local development.
- `BUDDY_ECO_API_TOKEN`: short-lived BuddyEco bearer token with read access.
- `BUDDY_BOARDROOM_API_URL`: Boardroom API base URL, e.g. `http://127.0.0.1:8750`.
- `BUDDY_BOARDROOM_TOKEN`: optional Boardroom bearer token if the deployment requires one.

The adapter checks BuddyEco agent registry, Knowledge Core records, Knowledge Core audit history and approvals, plus Boardroom health and agent directory. It never returns credentials. BuddyEco audit history requires the BuddyEco Knowledge Audit API branch to be present. The Knowledge Core and audit APIs are currently branch-level integrations, not production endpoints.

## Capability boundary in v1.0

- Local deterministic candidate analysis is active.
- BuddyEco and Boardroom connections are read-only.
- BuddyEco's `GET /v1/knowledge/search` remains approved-only; evidence remains UNVERIFIED even after owner approval.
- No external research fetch, provider inference, agent task dispatch, knowledge ingestion, approval decision, shell/computer execution, merge or deployment is enabled by this workspace.
- Boardroom provider mode is reported as returned by its service. A simulated Boardroom must not be described as live model reasoning.
- The dashboard's counts are sourced from API responses; missing/unreachable APIs are shown as not connected rather than replaced with sample metrics.

## Next integration gates

1. Confirm BuddyEco Knowledge Core PR #29 and audit-history PR #31 are independently reviewed and merged/available in a controlled test environment.
2. Add a separately reviewed write adapter for candidate submission and a second Buddy Knowledge Core Owner decision; retain idempotency and audit evidence.
3. Connect actual research providers and task dispatch only after provider credentials, budgets, data handling, timeout/retry rules and an approved agent runtime are verified.
4. Bind Boardroom recommendations to immutable evidence references and Owner decisions.
5. Run Forge and BuddyEco API integration tests against the same test database/service, then obtain independent security review.

A recommendation, provider capability or agent registration is not execution authority. Founder/Owner approval remains final.


## Governed intelligence-to-decision pipeline (follow-on)

The follow-on implementation adds a bounded Brave Search adapter and gated orchestration routes:

- `POST /api/research/plan`: checks a BuddyEco agent profile is `APPROVED`, verifies the configured BuddyEco bearer identity is a dedicated `agent` user, and creates a `RESEARCH_EXECUTION` Owner approval request.
- `POST /api/research/execute`: consumes the matching one-time Owner grant before any provider request, then performs at most 3 Brave Search requests with at most 5 HTTPS results per query. No automatic retries.
- `POST /api/research/knowledge-approval`: creates a separate `KNOWLEDGE_INGESTION` approval request bound to task ID, term, evidence IDs, source URLs and confidence.
- `POST /api/research/persist`: sends evidence to BuddyEco Knowledge Core only after that second Owner approval. The record remains `PENDING_REVIEW` until the Knowledge Core Owner separately approves retrieval.
- `POST /api/research/boardroom`: sends an evidence-backed, explicitly unverified recommendation to a separately configured Boardroom HTTPS endpoint. No Boardroom write route is guessed; the endpoint must be supplied and confirmed by the Boardroom service owner.

### Required environment

- `BUDDY_DARKMATTER_CONTROL_TOKEN`: random local control token, at least 32 characters. Send as `X-Buddy-Control-Token` to the research routes.
- `BUDDY_ECO_API_URL`: HTTPS BuddyEco API base URL (loopback HTTP is permitted only for local development).
- `BUDDY_ECO_AGENT_TOKEN`: short-lived bearer token for a dedicated BuddyEco user whose database role is `agent`; never use the Founder/Owner token here.
- `BRAVE_SEARCH_API_KEY`: Brave Search API key. The key is held server-side and is never returned to the dashboard.\n- `OPENAI_API_KEY` and `BUDDY_RESEARCH_SPECIALIST_MODEL`: optional pair enabling one specialist synthesis call per approved research task. The model is explicit configuration; there is no hard-coded model default.
- `BUDDY_BOARDROOM_RECOMMENDATION_URL` and `BUDDY_BOARDROOM_RECOMMENDATION_TOKEN`: optional explicit Boardroom endpoint and service credential. This is disabled until the canonical Boardroom write contract is confirmed.

### Research budget and provenance

- Per task: maximum 3 search queries; maximum 5 results per query; maximum 15 evidence rows; optional one specialist synthesis call capped at 900 output tokens and 20,000 input characters.
- HTTP connect/read timeout: 2/8 seconds. Response size cap: 512 KB. HTTPS only. Redirects refused. No automatic retries.
- These are request-count, token and time/size bounds, not a monetary spend cap. Brave plan pricing/remaining credits and OpenAI model pricing are not inferred by this adapter. Owner approval is required for every research task; the configured specialist model is included in the approval scope.
- Each evidence item retains a deterministic SHA-256 over source URL, title and excerpt; UTC capture timestamp; source URL/title/excerpt; external evidence ID; confidence; and approved agent profile ID. The optional model synthesis is a recommendation only, includes evidence IDs and uses the Responses API with `store=false`.
- The Knowledge Core rechecks the profile status and stores the record under the approving Owner's scope. The Knowledge Core evidence status remains `UNVERIFIED` even after retrieval approval.

### Two distinct Owner decisions

1. `RESEARCH_EXECUTION`: Owner authorizes one bounded search task. The requesting agent identity consumes this grant once before provider calls.
2. `KNOWLEDGE_INGESTION`: Owner authorizes one candidate submission. BuddyEco consumes the grant atomically with the persistent record write.
3. The resulting Knowledge Core record remains pending; the Owner separately approves or rejects retrieval through `POST /v1/knowledge/records/{id}/decision`.

A research approval does not approve knowledge ingestion. A knowledge-ingestion approval does not approve retrieval. Neither grants permission to publish externally, deploy, merge, execute computer operations or run arbitrary agent tasks.
