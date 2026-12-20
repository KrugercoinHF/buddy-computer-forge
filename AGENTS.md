# Agent Instructions — Buddy Computer Forge

These instructions apply to AI coding agents, including Qoder, working in this repository.

## Understand the control plane before acting

1. Read `README.md`, this file, `pyproject.toml`, and the relevant implementation and tests before editing.
2. Treat the README as the current documented product boundary: a FastAPI/SQLite control plane with owner authentication, one-time worker enrollment, node-scoped credentials, task leases, approval-gated execution semantics, and a paper-trading dashboard.
3. Verify claims against current code and tests. A documented capability, mock, simulation, or demo is not proof that it is enabled or operational in a deployed environment.
4. Inspect the current branch, issue, pull request, worker/task lifecycle, authentication, policy checks, and tests before changing them.

## Non-negotiable execution boundaries

- Preserve owner authentication and server-side authorization on every protected route. UI checks alone are not security controls.
- Preserve one-time, expiring worker enrollment and node-scoped worker credentials. Never log or commit enrollment codes, owner tokens, worker tokens, or their unredacted equivalents.
- Keep worker identity, node scope, workspace boundaries, leases, retries, revocation, and task ownership checks enforced on the server.
- Fail closed if authentication, task scope, approval, policy state, or worker identity is absent, expired, revoked, mismatched, or uncertain.
- An approval must be bound to the exact action, target, parameters, actor, and expiry. Do not broaden a prior approval to cover a different task or resource.
- Keep container execution disabled by default and preserve workspace read/write boundaries. Do not add arbitrary shell execution, unrestricted filesystem access, remote control, or privilege escalation without a separately approved design and security review.
- Do not expose the API beyond loopback, add remote worker access, open firewall ports, or change deployment/network configuration without explicit approval for the exact target.
- Keep audit events attributable and useful while excluding secrets and unnecessary personal data.

## Trading and financial boundary

- Preserve the documented `PAPER_ONLY` execution boundary.
- Market-data access described by the README is public and read-only. Balances, holdings, and fills in the paper ledger are simulations, not exchange account assets.
- Do not add exchange order placement, live balances, private account access, transfers, withdrawals, leverage, Futures, custody, or live trading without a separate explicit owner authorization and a reviewed execution design.
- Do not change paper balances, risk limits, kill-switch semantics, or approval requirements to simulate a successful live financial action.

## Authority and approval

The human project owner retains authority over consequential decisions. Obtain explicit approval for the exact target and action before:
- enabling or executing shell/container/computer operations or changing worker execution privileges;
- creating, exporting, rotating, or revoking owner/worker credentials or secrets;
- changing authentication, authorization, approval, network exposure, deployment, or production configuration;
- merging/closing pull requests, releasing, deploying, or changing repository access;
- making live provider calls that incur cost or performing any financial/external action.

Do not infer approval from silence, prior unrelated approvals, test success, or an agent's recommendation. Present the action, target, and material consequences before requesting approval.

## Engineering workflow

- Never commit directly to `main`. Use a focused branch based on the current `main`.
- Make the smallest safe change that satisfies the approved acceptance criteria.
- Preserve the existing FastAPI, SQLite, worker, and test architecture unless a reviewed change requires otherwise.
- Add regression tests for authentication, denial paths, scope mismatch, expiry, revocation, replay/idempotency, workspace confinement, and kill-switch behavior whenever relevant.
- Use fake/local providers in tests. Tests must not submit exchange orders, contact private provider accounts, or use production credentials.
- Run the repository's documented test command, `pytest`, when the environment permits. Report the exact command and result; do not claim tests ran when they did not.
- Never weaken, skip, or delete a security regression test merely to obtain a green result.

## Completion report

For each task, report the branch, exact paths and commit; the tests and checks actually run; any unverified behavior or blocker; the pull request; and any remaining owner approval. Distinguish BUILT, TESTED, and OPERATIONAL with evidence. A simulated task or passing unit test does not prove safe remote execution or production readiness.
