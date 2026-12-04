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
