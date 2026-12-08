# Buddy Trading Bot v1 status

- [x] Isolated paper-only signal, sizing, approval and simulated-fill foundation.
- [x] Closed-candle EMA 9/21 engine.
- [x] Binance Spot public-data adapter for ticker, server time and klines.
- [x] Owner-authenticated FastAPI routes mounted through buddy.ui_app:app.
- [x] Persistent SQLite paper balances, positions, proposals, fills and audit history.
- [x] Separate owner approval and paper execution actions.
- [x] Emergency paper-trading stop and resume confirmation.
- [x] Dashboard labels live Binance market data separately from virtual paper-account data.
- [ ] CI verification on the dashboard integration branch.
- [ ] Local runtime verification against port 8741 and live Binance endpoints.
- [ ] Screenshot capture from the local dashboard.
- [ ] Independent security review before considering any broader execution scope.
- [ ] Deterministic backtesting/replay and optional ZAR reporting.

No live orders have been implemented or placed. No Binance account was accessed and no funds were accessed or moved.
