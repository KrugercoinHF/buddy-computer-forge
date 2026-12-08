# Buddy Trading Bot v1

Owner-controlled Binance Spot monitoring and paper-trading foundation.

## Safety state
- Exchange market data: read-only.
- Order execution: PAPER ONLY.
- Live trading: hard-disabled; no live order adapter exists.
- Withdrawals/transfers: unsupported and out of scope.
- Every proposed order must pass risk checks and receive a fresh owner approval token.
- Approval is single-use, expires, and is bound to the exact symbol, side, quantity and reference price.
- No API keys or secrets belong in this repository.

## v1 scope
1. Consume externally retrieved Binance Spot market snapshots (the connected Binance tool currently supplies public market data only).
2. Generate transparent EMA crossover signals from closed candles.
3. Apply configurable position sizing, max-notional and stop-distance checks.
4. Create a pending proposal for owner review.
5. Execute approved proposals only against the local paper broker.
6. Record an append-only JSONL audit trail.

## Deliberate exclusions
No real-money order placement, futures, leverage, margin, withdrawals, custody, or unattended live execution. Do not add a live adapter until a separately reviewed exchange integration, secure secret store, account permissions, kill switch, idempotency, reconciliation, and explicit owner authorization are implemented.

## Run
Python 3.11+, standard library only.

```bash
python -m unittest discover -s trading/buddy_trader/tests -v
python -m trading.buddy_trader --help
```

This software is infrastructure, not a recommendation to buy or sell any asset. Backtest and paper-trade before considering any future live integration.
