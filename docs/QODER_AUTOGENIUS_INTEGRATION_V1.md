# Qoder ↔ AutoGenius integration v1

## Decision

AutoGenius remains the sole coordinator. Qoder Cloud Agents is a specialist
engineering execution provider. It does not receive coordinator, approval,
billing, deployment, or unrestricted computer authority.

This adapter uses Qoder's official Python Cloud Agents SDK (`qca-sdk`) and
Managed API. It is distinct from Qoder's local Agent SDK (`qoder-agent-sdk`).

## Current implementation

- Lazy, optional SDK import; importing Buddy does not contact Qoder.
- Live dispatch is disabled unless `BUDDY_QODER_ENABLED=1`.
- Uses an existing Qoder Agent and Environment. The adapter never creates
  reusable Qoder resources automatically.
- Requires a workflow-bound, expiring Owner approval with exact scope
  `qoder.session.create_and_message`.
- Creates one Qoder session and sends one task message.
- SDK retries are disabled for the dispatch client to reduce duplicate writes.
- Credentials are read from environment variables and never returned by status.
- Fake-client tests cover approval validation, disabled mode, session creation
  and message submission without making network calls.

## Configuration

Install the optional dependency:

```bash
python -m pip install '.[qoder-cloud]'
```

Set these secrets/configuration values in the deployment secret manager:

- `BUDDY_QODER_ENABLED=0` (default; keep disabled until reviewed)
- `QODER_ACCESS_TOKEN` (or `QODER_PAT`)
- `QODER_AGENT_ID` (pre-created least-privilege agent)
- `QODER_ENVIRONMENT_ID` (pre-created isolated environment)
- Optional `QODER_MANAGED_BASE_URL`, default
  `https://api.qoder.com/api/v1/cloud`

Do not commit credentials or put them in issue comments. Use a dedicated
service account where available and restrict its workspace access.

## Dispatch contract

The internal adapter requires:
- workflow ID;
- task prompt (1–12,000 characters);
- approval ID;
- authenticated Owner attribution;
- exact scope `qoder.session.create_and_message`;
- expiry timestamp in UTC.

The adapter does not itself establish that an arbitrary caller is the Owner.
The calling API must derive the approval object from Buddy's trusted approval
gateway, not from untrusted request JSON. Do not expose this adapter directly
as an unauthenticated route.

## Explicitly not implemented

- No credentials or Qoder account have been connected in this repository.
- No live Qoder session has been created or billed.
- No webhook/SSE consumer or durable callback reconciliation is wired yet.
- No repository mount, GitHub write access, PR creation, merge, deployment or
  computer-control permission is granted by this adapter.
- The existing outsourcing workflow API does not yet call this adapter. That
  wiring is blocked on a trusted, persisted, one-time approval gateway and
  callback/event persistence.

## Acceptance sequence

1. Configure a dedicated Qoder service account, least-privilege Agent and
   isolated Environment.
2. Keep `BUDDY_QODER_ENABLED=0`; verify status/readiness without dispatch.
3. Run the fake-client adapter tests.
4. Implement the trusted approval-gateway adapter and durable dispatch ledger.
5. Only then enable live dispatch for a read-only repository inspection.
6. Capture Qoder session events, artifacts and independent test evidence.
7. Require Owner review before any branch write, PR creation, merge or deploy.

## Official references

- https://docs.qoder.com/cloud-agents/quickstart
- https://docs.qoder.com/cloud-agents/sdk/python
- https://docs.qoder.com/cloud-agents/overview
