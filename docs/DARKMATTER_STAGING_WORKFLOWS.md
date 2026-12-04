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
