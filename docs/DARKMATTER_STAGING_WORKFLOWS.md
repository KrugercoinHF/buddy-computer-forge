# DarkMatter staging workflow operations

## What is implemented

`.github/workflows/darkmatter-staging-acceptance.yml` exposes one explicit acceptance phase per manually dispatched run. Every phase uses the GitHub `staging` environment, so the environment protection gate runs before the job can access its environment secrets.

Phases are deliberately separate because BuddyEco has two distinct Owner decisions:
1. `plan` creates a `RESEARCH_EXECUTION` approval request.
2. The Owner approves that request in BuddyEco.
3. `execute` consumes the one-time approval and performs bounded live research.
4. `ingest-plan` creates the separate `KNOWLEDGE_INGESTION` approval request.
5. The Owner approves that request in BuddyEco.
6. `persist` consumes the second approval and writes the Knowledge Core candidate.
7. `verify` reads the persisted record using a separate Owner identity.
8. `boardroom` publishes the evidence-linked recommendation.
9. `verify-boardroom` reads back the recommendation and its audit history, then builds the fail-closed acceptance manifest from all phase artifacts.

The workflow does not approve BuddyEco requests, trigger Boardroom deliberation, approve a recommendation, or execute a consequential action.

## Required GitHub Environment setup

A repository administrator must configure this manually in **Settings → Environments → New environment → `staging`**. The GitHub repository connector used for code changes does not expose environment protection-rule or environment-secret administration.

Configure:
- Required reviewers: the Founder/Owner GitHub account.
- Prevent self-review: enabled.
- Administrator bypass: disabled.
- Deployment branches: the approved release branch (for example `main`).
- Optional wait timer: choose an explicit review delay if wanted.

**Important interaction:** with Prevent self-review enabled, the person who starts a run cannot approve that same run. Therefore a trusted maintainer/automation identity must dispatch the workflow; the Founder/Owner then approves the environment deployment. If the Founder/Owner starts the run personally and is the only required reviewer, GitHub will correctly block that run because self-approval is prohibited.

## Environment secrets

Add these secrets to the `staging` environment only. Do not put credentials in repository variables, workflow inputs, committed files, or the Git-backed work queue.

| Secret | Purpose |
|---|---|
| `STAGING_BUDDYECO_URL` | BuddyEco staging API base URL |
| `STAGING_BUDDYECO_AGENT_TOKEN` | Dedicated approved specialist/service identity |
| `STAGING_BUDDYECO_OWNER_TOKEN` | Separate Owner read-back identity |
| `STAGING_BRAVE_SEARCH_API_KEY` | Bounded live research provider |
| `STAGING_OPENAI_API_KEY` | Optional specialist synthesis |
| `STAGING_BOARDROOM_RECOMMENDATION_URL` | Boardroom `POST /api/recommendations` endpoint |
| `STAGING_BOARDROOM_INGESTION_TOKEN` | Dedicated Boardroom ingestion service credential |
| `STAGING_BOARDROOM_API_URL` | Boardroom API base URL |
| `STAGING_BOARDROOM_OWNER_TOKEN` | Separate Boardroom Owner read-back identity |

Do not reuse the Owner token as an agent, provider, queue, or Boardroom ingestion credential.

## Running the phases

The workflow is not dispatchable until this workflow file is present on the repository default branch. After the draft PR has been reviewed, reconciled, and explicitly authorized for merge, use GitHub Actions → DarkMatter Staging Acceptance → Run workflow.

Use the same stable `task_id` for every phase. Each run uploads a uniquely named artifact containing its phase output and GitHub run metadata. For every phase after `plan`, supply the previous run ID and exact artifact name shown on the previous run.

| Phase | Required inputs | Output artifact |
|---|---|---|
| `plan` | task_id, agent_profile_id, queries | `research-approval-request.json` |
| `execute` | previous plan artifact, Owner-approved approval_id | `provider-response.json`, `source-hashes.json` |
| `ingest-plan` | previous research artifact, term | `ingestion-approval-request.json` |
| `persist` | previous research artifact, term, second Owner-approved approval_id | `knowledge-core-record.json` |
| `verify` | record_id | `owner-readback.json` |
| `boardroom` | previous research artifact, term, record_id | `boardroom-recommendation.json` |
| `verify-boardroom` | recommendation_id, all preceding phase run IDs | `boardroom-audit.json`, `acceptance-manifest.json` |

The final `evidence_run_ids` input is a newline-separated list of the prior plan, execute, ingestion-plan, persist, verify and Boardroom workflow run IDs. The final phase downloads their actual GitHub artifacts and checks that all required evidence files exist and agree on task ID and source hashes.

The manifest reports `PASS` only when every required artifact and cross-check is present. `PASS` means the integration evidence was collected; it explicitly leaves `owner_decision=NOT_GRANTED` and `execution=NOT_EXECUTED`.

## Worker-dispatch limitation — do not bypass

The current BuddyEco PR #43 branch contains a durable BuddyGrokBot worker for Muse handoffs, but its worker claims the oldest eligible Muse task. It does not expose a task-ID-scoped DarkMatter research dispatch contract, and its provider adapter performs bounded chat inference rather than the Brave evidence collection performed by Forge. Dispatching an arbitrary DarkMatter task ID to that worker would risk processing an unrelated Muse task and would falsely label chat output as research evidence.

For that reason, this PR does **not** add the proposed Git-backed queue/dispatcher/worker chain yet. First add and independently test a BuddyEco DarkMatter task model/API with:
- explicit task ID and immutable request payload;
- one-to-one approved agent profile binding;
- task-scoped atomic claim/lease and idempotency;
- a dedicated research capability contract, distinct from Muse chat;
- bounded provider policy, source capture and provenance response;
- owner-gated authorization consumption;
- append-only audit events and authenticated task result read-back.

Only after that API exists should a Git-backed queue or event dispatcher invoke it. The queue must be append-only, handle concurrent Git pushes with bounded retry/rebase, and never rely on GitHub Actions concurrency as its durability mechanism.

## Release safety

This workflow file is added to the existing DarkMatter feature branch and remains subject to PR review. It cannot be used until the PR is reconciled into the default branch and the staging environment is configured. No staging secrets are created by this change. No real integration has been run by adding the workflow. A green workflow syntax/CI check is not live-service evidence.


## Queue/dispatcher design review — mandatory before implementation

The Git-backed queue/dispatcher/worker chain is **not implemented in this PR**. The following review findings are accepted as release-blocking design requirements for its future implementation; they are not represented as fixes already deployed.

1. **Upstream branch filter:** if `workflow_run.branches` is used, it filters the branch of the upstream workflow run, not the branch checked out by the job. The Producer is a `workflow_dispatch` run on the default/release branch, so use the actual upstream branch (for example `main`) or omit the filter. Checking out `work-queue` does not change this filter.
2. **Claim-before-dispatch ordering:** append the claim event, commit/push it, verify the durable queue state, and only then dispatch the worker. Never dispatch while the queue still records the task as pending.
3. **Concurrent queue writers:** all queue writers must use one shared bounded push/rebase retry helper and verify the resulting remote state. A failed push after a side effect must not be silently treated as success. Queue operations also need idempotency and task-scoped claim/lease semantics; Git rebase alone is not a transaction or a complete concurrency-control design.
4. **Empty queue path:** every post-claim commit, dispatch, and failure-handling step must be guarded by the explicit claim output. An empty queue is a successful no-op, not a failed empty commit.
5. **Environment gates:** do not put every stage behind one environment and assume approvals are deduplicated. Separate queue mutation from credential-releasing execution (for example `staging-write` and `staging-execute`) and minimize approval prompts. The current phase-based acceptance workflow is a different design: each manually dispatched phase is a separate workflow run and its `staging` environment gate is evaluated for that run. It does not implement the four-job queue chain described in the earlier proposal.
6. **Failure evidence:** intermediate uploads must not mask the provider/worker failure. Write a structured `failure.json` from an `if: always()` step and use warning behavior for intermediate artifact upload when no output exists. Reserve strict missing-file failure for the final acceptance bundle, which must report `BLOCKED` when prerequisites or required evidence are absent.

### Additional hardening requirements

- Correct the workflow-chain explanation: Producer → Dispatcher is one `workflow_run` hop when the Worker is started with `workflow_dispatch`. An independently triggered Acceptance workflow can add a hop; do not incorrectly describe the proposed chain as three `workflow_run` levels.
- Check GitHub attestation eligibility for this repository visibility/plan before adding `actions/attest-build-provenance`. If unavailable, produce a detached signature over a deterministic SHA-256 manifest and retain the verification instructions. Attestation/signature verification must be tied to the exact workflow run and evidence bundle.
- Acceptance must run its failure-evidence path even when research fails (for example `if: always()` with prerequisite inspection). Missing prerequisites yield `BLOCKED`, never `CLEAR` or a missing manifest.
- Prefer the built-in `GITHUB_TOKEN` for `workflow_dispatch` where repository permissions and workflow policy allow it; use a PAT only when an observed permission limitation requires one, and document its scope/rotation.
- Validate every task ID before it enters a filename, command argument, or commit message, using a strict allowlist such as `^[a-z0-9][a-z0-9-]{2,63}$`.
- Producer enqueue must be idempotent: reject or return the existing active task when the same task ID is already pending or claimed. Enforce this atomically, not only with a read-then-append check vulnerable to races.
- Add a Boardroom health preflight before expensive research. A failed health check must produce a named blocker and a `BLOCKED` evidence manifest without consuming research budget.

## Milestone exit criteria — all mandatory

The live BuddyEco-to-Forge/Boardroom milestone remains **BLOCKED** until every item below is proven by the final acceptance bundle:

1. The durable queue contains separate `pending`, `claimed`, and `completed` events for the same task ID, each with a distinct UTC timestamp and attributable actor/run identity.
2. The acceptance manifest contains every required artifact and non-null service-returned record IDs; artifact presence alone is insufficient.
3. `owner-readback.json` is obtained with the separate Owner credential, and its identity/authorization evidence is recorded without exposing the token.
4. `boardroom-audit.json` contains the actual publication audit event and timestamp, demonstrably later than the Knowledge Ingestion approval event.
5. The evidence bundle's provenance is independently verified against the exact workflow run ID, using GitHub attestation where eligible or a detached signature over the SHA-256 manifest otherwise. The verification result and verifier identity/time must be retained.

A CI pass, simulated response, locally assembled manifest, or workflow dispatch is not live integration evidence. Any missing artifact, missing record ID, failed preflight, identity mismatch, hash mismatch, or unverified provenance produces `BLOCKED`; there is no fallback to `CLEAR`.

## Current workflow status clarification

The present phase workflow still uses one `staging` environment for each separately dispatched phase. The proposed `staging-write` / `staging-execute` split applies to the future multi-workflow queue chain and has not yet been configured. The current manifest builder's `PASS` means only its present set of collected artifacts passed its checks; it is not the final milestone acceptance status defined above. The final integrated acceptance implementation must emit `BLOCKED` until all five exit criteria and the Boardroom preflight are satisfied.
