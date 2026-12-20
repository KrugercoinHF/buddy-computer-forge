# Buddy Computer Forge

Buddy Computer Forge is the local control plane for a bounded compute fabric. It provides:

- FastAPI backend with SQLite persistence
- Owner bearer-token authentication
- Owner-issued, one-time worker enrollment codes
- Node-scoped worker credentials with centralized authentication
- Node revocation and token rotation
- Queued tasks and claim/lease/retry flow
- Mission planning with ordered tasks
- Approval-gated container task semantics (no container execution adapter; execution requests fail closed)
- Bounded workspace reads for local worker execution
- Dashboards for Forge operations, BuddyView, Buddy Trading Bot and BuddyForge Publishing Studio

## Local quick start

~~~bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
export BUDDY_OWNER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741
~~~

On Windows (PowerShell) the same steps are wrapped by `./scripts/start.ps1`, and a node worker can be started with `./scripts/start-worker.ps1`.

Open:

- http://127.0.0.1:8741/
- http://127.0.0.1:8741/buddyview
- http://127.0.0.1:8741/trading
- http://127.0.0.1:8741/publishing
- http://127.0.0.1:8741/docs

The full UI application is **buddy.ui_app:app**. Running **buddy.main:app** directly serves the base Forge API and does not mount the optional dashboard routers.

## Buddy Trading Bot dashboard

The Trading Bot dashboard at **/trading** uses read-only Binance Spot public market data from **https://data-api.binance.vision**. It requests 24-hour Spot ticker statistics, exchange server time and closed Spot klines for BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT and XRPUSDT. No Binance API key or private-account connection is used.

All account balances, holdings and fills shown by this module are virtual and persisted in a local SQLite paper ledger. The default paper starting balance is 1,000 USDT. It is not a Binance wallet balance and does not represent funds owned by the operator.

The dashboard requires the existing Forge owner bearer token. Paste it into the dashboard's session field; the page holds it in memory only and does not write it to local or session storage. State-changing routes retain the existing owner authentication boundary.

Optional local configuration:

~~~bash
export BUDDY_TRADING_DB_PATH="./data/buddy_trading.db"
export BUDDY_PAPER_STARTING_USDT="1000"
export BUDDY_PAPER_MAX_NOTIONAL_USDT="100"
~~~

Restart the service after changing these values. The starting balance seeds a new paper account only; it does not reset an existing account.

**Execution boundary:** PAPER_ONLY. Proposal creation, owner approval and paper execution are separate actions. Approval does not execute a proposal. Paper execution requires a second exact owner confirmation. The kill switch blocks new proposals and paper fills. There is no exchange order adapter, Futures, leverage, withdrawal, custody, or private Binance account interface.

## Owner-issued worker enrollment

1. Create a one-time enrollment invitation as the owner:

~~~bash
curl -X POST http://127.0.0.1:8741/api/nodes/enrollments \
  -H "Authorization: Bearer $BUDDY_OWNER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"node_id":"worker-01","name":"Workshop PC","ttl_minutes":15}'
~~~

2. Copy the returned enrollment_code to the worker machine.

3. Redeem it once on the worker:

~~~bash
export BUDDY_SERVER='http://127.0.0.1:8741'
python -m worker.agent --enroll --enrollment-code 'ONE_TIME_CODE'
~~~

The worker saves its node ID and node token to .buddy-node.json with restrictive file permissions. The enrollment code cannot be reused.

4. Start the worker:

~~~bash
python -m worker.agent --workspace ./workspace
~~~

## Node administration

Rotate a worker token:

~~~bash
curl -X POST http://127.0.0.1:8741/api/nodes/worker-01/rotate-token \
  -H "Authorization: Bearer $BUDDY_OWNER_TOKEN"
~~~

Revoke a worker:

~~~bash
curl -X POST http://127.0.0.1:8741/api/nodes/worker-01/revoke \
  -H "Authorization: Bearer $BUDDY_OWNER_TOKEN"
~~~

Revoked workers cannot heartbeat, claim tasks, renew leases, or submit results.

## Tests

~~~bash
pytest
~~~

The Trading Bot API tests use a stubbed Binance response for deterministic tests. The production market-data client does not synthesize or substitute market prices when the Binance endpoint fails; the dashboard shows a degraded/error state instead.

## Security notes

- Bind to localhost only unless you intentionally want remote network exposure.
- Use HTTPS for any non-loopback deployment; enrollment responses contain a permanent worker token.
- Keep the owner token in a secret manager.
- Worker tokens are stored only as SHA-256 hashes on the server.
- Enrollment codes are single-use and expire automatically.
- Container execution is not implemented. Keep it disabled; setting `BUDDY_ENABLE_CONTAINERS=1` does not execute code and execution requests fail closed with HTTP 501.
- Worker file reads are confined to the workspace root.
- Never commit the local Trading Bot SQLite database or WAL files.

## DarkMatter intelligence core

A local, provenance-first discovery engine that surfaces candidate patterns across independent evidence sources for human review. It does not claim findings are verified facts, make external provider calls, or execute actions. See [DarkMatter Core documentation](docs/DARKMATTER_CORE.md) and [safe configuration example](docs/darkmatter.env.example).


## DarkMatter Core and AI Boardroom evidence desk

The DarkMatter research workspace remains a separate, loopback-first service. The Boardroom evidence desk is a separate service and does not change the legacy meeting simulator from simulation-only mode.

- Boardroom service: `uvicorn boardroom_app:app --host 127.0.0.1 --port 8750`
- Configure separate `BOARDROOM_OWNER_TOKEN` and `BOARDROOM_DARKMATTER_INGESTION_TOKEN` secrets. Never reuse the BuddyEco Owner credential as a service credential.
- Open `/recommendations` to review provenance-bearing DarkMatter recommendations.
- Live provider deliberation requires explicit `BOARDROOM_LIVE_PROVIDER=true`, a server-side provider key, and an Owner-triggered request.
- Every recommendation remains unexecuted. An Owner decision is recorded but does not execute a task, merge code, deploy services, publish externally, or spend money.

See `docs/DARKMATTER_BOARDROOM_INTEGRATION.md` for the API contract and acceptance requirements.
## Multi-node local model workers

Buddy Computer Forge can enroll multiple machines as bounded workers and route a local Ollama task to one selected node. Each machine keeps its own model runtime; model inference stays on that machine's loopback Ollama endpoint.

See [Multi-Node Local Model Workers V1](docs/MULTI_NODE_LOCAL_MODEL_WORKERS_V1.md) for enrollment, model setup, task submission, lease recovery, and validation steps.

Supported local model task types:
- `ollama_list_models` - discover models installed on one enrolled node.
- `ollama_chat` - run a bounded inference request against an installed, optionally allowlisted model on that node.

No arbitrary shell or model-generated code execution is added. Task results still require independent review before they are treated as verified work.

