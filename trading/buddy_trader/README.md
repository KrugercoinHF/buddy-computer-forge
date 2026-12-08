# Buddy Trading Bot v1 dashboard integration

## Runtime

The dashboard is mounted by **buddy.ui_app:app**:

~~~bash
uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741
~~~

Open **http://127.0.0.1:8741/trading**. The dashboard obtains market data through the owner-authenticated Forge API; it does not call Binance directly from the browser.

## Market data and signals

- Public-only Binance Spot endpoints are used through **https://data-api.binance.vision**.
- The backend reads **/api/v3/ticker/24hr**, **/api/v3/time** and **/api/v3/klines**.
- Symbols are restricted to BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT and XRPUSDT.
- 24-hour base and quote volumes, price change, last price and Binance timestamp are displayed.
- EMA 9/21 signals use only candles whose close time is earlier than the Binance server time.
- No synthetic or cached market prices are returned as real data. Errors are returned as degraded state.
- The default candle interval is 15 minutes; the proposal API also accepts 1 hour and 4 hour intervals.

## Paper account safety

- Execution mode is hard-coded to PAPER_ONLY.
- Paper balances, positions, proposals, fills and append-only audit events are persisted in SQLite.
- New proposals are created only from a fresh BUY signal. v1 supports long Spot BUY proposals only; SELL signals are informational and no short selling is supported.
- A proposal has a 2% reference stop level, a bounded quote notional, and a five-minute expiry.
- Owner approval requires the exact phrase **APPROVE PAPER TRADE** and only changes the proposal state to APPROVED.
- Execution is a separate endpoint and user action requiring the exact phrase **EXECUTE PAPER TRADE**.
- The paper fill is unique per proposal ID and the balance/position update is committed in one SQLite transaction.
- Emergency stop requires **STOP PAPER TRADING**; resuming requires **RESUME PAPER TRADING**.
- All write endpoints require the existing Buddy Forge owner bearer token.
- No API secrets, exchange keys, private account endpoints, live order methods, Futures, leverage or withdrawals are implemented.

The default paper account starts with 1,000 virtual USDT on first initialization. Set BUDDY_PAPER_STARTING_USDT before the first run to choose a different virtual amount. Set BUDDY_PAPER_MAX_NOTIONAL_USDT to change the per-proposal hard cap (default 100 USDT). Existing account balances are not reset by changing the environment.

## Tests

~~~bash
pytest trading/buddy_trader/tests -q
~~~

The API tests stub the market-data client to remain deterministic and never place an exchange order. Live endpoint availability and the actual local port must be verified on the operator's machine.
