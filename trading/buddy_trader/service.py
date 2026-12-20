"""Binance Spot market data and persistent paper-account services.

This module deliberately contains no exchange order, futures, leverage,
withdrawal, or private-account functionality.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
from typing import Any, Iterable

import requests

from .engine import Candle, Proposal, Signal, build_proposal, generate_signal

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT")
INTERVALS = ("15m", "1h", "4h")
QUOTE_ASSET = "USDT"
BINANCE_SPOT_DATA_BASE = "https://data-api.binance.vision"
STALE_AFTER_SECONDS = 90
DEFAULT_STARTING_BALANCE = 1000.0
DEFAULT_MAX_NOTIONAL = 100.0
DEFAULT_FEE_RATE = 0.001


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_from_ms(value: int | float) -> str:
    return datetime.fromtimestamp(float(value) / 1000.0, tz=timezone.utc).isoformat()


def _positive_number(value: Any, field: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError(f"{field} must be finite and greater than zero")
    return parsed


def _env_positive(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be numeric") from exc
    if not math.isfinite(value) or value <= 0:
        raise RuntimeError(f"{name} must be finite and greater than zero")
    return value


class BinanceSpotClient:
    """Read-only Binance Spot public market-data client."""

    def __init__(self, *, base_url: str = BINANCE_SPOT_DATA_BASE, timeout: float = 8.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "BuddyTradingBot/1.0", "Accept": "application/json"})

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(
            f"{self.base_url}{path}",
            params=params or {},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def get_market_data(self, symbols: Iterable[str] = SYMBOLS, interval: str = "15m") -> dict[str, Any]:
        requested = tuple(dict.fromkeys(symbols))
        if not requested or any(symbol not in SYMBOLS for symbol in requested):
            raise ValueError("Only the configured USDT Spot watchlist symbols are allowed")
        if interval not in INTERVALS:
            raise ValueError("Unsupported candle interval")

        received_at = utc_now()
        assets: dict[str, dict[str, Any]] = {}
        signals: dict[str, dict[str, Any]] = {}
        errors: list[dict[str, str]] = []

        try:
            server = self._get_json("/api/v3/time")
            server_time_ms = int(server["serverTime"])
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            server_time_ms = None
            errors.append({"scope": "exchange_time", "message": f"Binance Spot server time unavailable: {type(exc).__name__}"})

        ticker_rows: dict[str, dict[str, Any]] = {}
        try:
            raw_tickers = self._get_json(
                "/api/v3/ticker/24hr",
                {"symbols": json.dumps(list(requested), separators=(",", ":"))},
            )
            if not isinstance(raw_tickers, list):
                raise ValueError("Unexpected 24-hour ticker response")
            ticker_rows = {str(row.get("symbol")): row for row in raw_tickers if isinstance(row, dict)}
        except (requests.RequestException, ValueError, TypeError) as exc:
            errors.append({"scope": "tickers", "message": f"Binance Spot ticker request failed: {type(exc).__name__}"})

        for symbol in requested:
            ticker = ticker_rows.get(symbol)
            if ticker:
                try:
                    price = _positive_number(ticker.get("lastPrice"), "lastPrice")
                    close_time = int(ticker.get("closeTime"))
                    price_change_percent = float(ticker["priceChangePercent"])
                    base_volume = float(ticker["volume"])
                    quote_volume = float(ticker["quoteVolume"])
                    high_price = float(ticker["highPrice"])
                    low_price = float(ticker["lowPrice"])
                    if not all(math.isfinite(value) for value in (price_change_percent, base_volume, quote_volume, high_price, low_price)):
                        raise ValueError("ticker contains a non-finite numeric field")
                    if min(base_volume, quote_volume) < 0 or min(high_price, low_price) <= 0:
                        raise ValueError("ticker contains an out-of-range numeric field")
                    age = max(0.0, (received_at.timestamp() * 1000 - close_time) / 1000)
                    assets[symbol] = {
                        "symbol": symbol,
                        "last_price": price,
                        "price_change_percent": price_change_percent,
                        "base_volume_24h": base_volume,
                        "quote_volume_24h": quote_volume,
                        "high_24h": high_price,
                        "low_24h": low_price,
                        "data_timestamp": iso_from_ms(close_time),
                        "received_at": received_at.isoformat(),
                        "age_seconds": round(age, 2),
                        "stale": age > STALE_AFTER_SECONDS,
                        "source": "Binance Spot REST /api/v3/ticker/24hr",
                        "market_type": "SPOT",
                    }
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    errors.append({"scope": symbol, "message": f"Invalid Binance ticker payload: {type(exc).__name__}"})
            else:
                errors.append({"scope": symbol, "message": "No Binance Spot 24-hour ticker returned for this symbol"})

            try:
                raw_klines = self._get_json(
                    "/api/v3/klines",
                    {"symbol": symbol, "interval": interval, "limit": 100},
                )
                if not isinstance(raw_klines, list):
                    raise ValueError("Unexpected kline response")
                candles: list[Candle] = []
                latest_closed_time: int | None = None
                for row in raw_klines:
                    if not isinstance(row, list) or len(row) < 7:
                        continue
                    close_time = int(row[6])
                    is_closed = server_time_ms is not None and close_time < server_time_ms
                    close_price = _positive_number(row[4], "candle close")
                    candles.append(Candle(close=close_price, closed=is_closed))
                    if is_closed:
                        latest_closed_time = close_time
                if server_time_ms is None:
                    raise ValueError("Cannot verify candle closure without Binance server time")
                signal = generate_signal(symbol, candles, fast_period=9, slow_period=21)
                signals[symbol] = {
                    "symbol": symbol,
                    "action": signal.action,
                    "fast_ema": signal.fast_ema,
                    "slow_ema": signal.slow_ema,
                    "reason": signal.reason,
                    "interval": interval,
                    "closed_candles": sum(1 for candle in candles if candle.closed),
                    "last_closed_candle_at": iso_from_ms(latest_closed_time) if latest_closed_time else None,
                    "source": "Binance Spot REST /api/v3/klines",
                    "status": "READY",
                }
            except (requests.RequestException, ValueError, TypeError, KeyError, OverflowError) as exc:
                signals[symbol] = {
                    "symbol": symbol,
                    "action": "UNAVAILABLE",
                    "reason": f"Signal unavailable: {type(exc).__name__}",
                    "interval": interval,
                    "source": "Binance Spot REST /api/v3/klines",
                    "status": "UNAVAILABLE",
                }
                errors.append({"scope": f"{symbol}_klines", "message": f"Binance Spot candle request failed or was insufficient: {type(exc).__name__}"})

        return {
            "exchange": "BINANCE",
            "market_type": "SPOT",
            "source": BINANCE_SPOT_DATA_BASE,
            "server_time": iso_from_ms(server_time_ms) if server_time_ms is not None else None,
            "received_at": received_at.isoformat(),
            "assets": [assets[symbol] for symbol in requested if symbol in assets],
            "signals": [signals[symbol] for symbol in requested if symbol in signals],
            "errors": errors,
        }


class TradingStore:
    """SQLite-backed paper ledger, approvals, kill switch, and append-only audit."""

    def __init__(self, path: str | Path | None = None):
        configured = path or os.getenv(
            "BUDDY_TRADING_DB_PATH",
            str(Path(__file__).resolve().parents[2] / "data" / "buddy_trading.db"),
        )
        self.path = Path(configured).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self) -> None:
        starting_balance = _env_positive("BUDDY_PAPER_STARTING_USDT", DEFAULT_STARTING_BALANCE)
        with closing(self._connect()) as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS paper_account (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    quote_asset TEXT NOT NULL,
                    cash_balance REAL NOT NULL,
                    starting_balance REAL NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS paper_positions (
                    symbol TEXT PRIMARY KEY,
                    quantity REAL NOT NULL,
                    average_entry_price REAL NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS paper_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL CHECK (side = 'BUY'),
                    quantity REAL NOT NULL,
                    reference_price REAL NOT NULL,
                    stop_price REAL NOT NULL,
                    max_notional REAL NOT NULL,
                    signal_reason TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('PENDING','APPROVED','FILLED','REJECTED','EXPIRED'))
                );
                CREATE TABLE IF NOT EXISTS paper_fills (
                    fill_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL UNIQUE,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    price REAL NOT NULL,
                    fee REAL NOT NULL,
                    total REAL NOT NULL,
                    filled_at TEXT NOT NULL,
                    FOREIGN KEY (proposal_id) REFERENCES paper_proposals(proposal_id)
                );
                CREATE TABLE IF NOT EXISTS paper_control (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    halted INTEGER NOT NULL DEFAULT 0,
                    reason TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS paper_audit (
                    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    proposal_id TEXT,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            now = utc_now().isoformat()
            db.execute(
                "INSERT OR IGNORE INTO paper_account (id,quote_asset,cash_balance,starting_balance,updated_at) VALUES (1,?,?,?,?)",
                (QUOTE_ASSET, starting_balance, starting_balance, now),
            )
            db.execute(
                "INSERT OR IGNORE INTO paper_control (id,halted,reason,updated_at) VALUES (1,0,'',?)",
                (now,),
            )

    @staticmethod
    def _audit(db: sqlite3.Connection, event_type: str, detail: dict[str, Any], proposal_id: str | None = None) -> None:
        db.execute(
            "INSERT INTO paper_audit (event_type,proposal_id,detail_json,created_at) VALUES (?,?,?,?)",
            (event_type, proposal_id, json.dumps(detail, sort_keys=True), utc_now().isoformat()),
        )

    def record_action_outcome(
        self, event_type: str, *, outcome: str, action: str,
        proposal_id: str | None = None, reason_code: str | None = None,
    ) -> None:
        """Persist a redacted workflow outcome; never pass secrets or raw request bodies."""
        allowed_events = {
            "PROPOSAL_REJECTED", "OWNER_APPROVAL_DENIED", "OWNER_APPROVAL_FAILED",
            "PAPER_EXECUTION_DENIED", "PAPER_EXECUTION_FAILED", "CONTROL_ACTION_DENIED",
        }
        if event_type not in allowed_events:
            raise ValueError("Unsupported workflow audit event")
        detail = {
            "action": action[:64], "outcome": outcome[:32],
            "reason_code": (reason_code or "unspecified")[:64],
            "execution_mode": "PAPER_ONLY",
        }
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._audit(db, event_type, detail, proposal_id)
                db.commit()
            except Exception:
                db.rollback()
                raise

    @staticmethod
    def _proposal_dict(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    def control(self) -> dict[str, Any]:
        with closing(self._connect()) as db:
            row = db.execute("SELECT halted,reason,updated_at FROM paper_control WHERE id=1").fetchone()
            return {"halted": bool(row["halted"]), "reason": row["reason"], "updated_at": row["updated_at"]}

    def account_overview(self, market_prices: dict[str, float] | None = None) -> dict[str, Any]:
        market_prices = market_prices or {}
        with closing(self._connect()) as db:
            account = dict(db.execute("SELECT * FROM paper_account WHERE id=1").fetchone())
            positions = [dict(row) for row in db.execute("SELECT * FROM paper_positions ORDER BY symbol")]
            proposals = [self._proposal_dict(row) for row in db.execute(
                "SELECT * FROM paper_proposals ORDER BY created_at DESC LIMIT 30"
            )]
            fills = [dict(row) for row in db.execute(
                "SELECT * FROM paper_fills ORDER BY filled_at DESC LIMIT 30"
            )]
            audit_rows = [dict(row) for row in db.execute(
                "SELECT * FROM paper_audit ORDER BY audit_id DESC LIMIT 50"
            )]
        for position in positions:
            current = market_prices.get(position["symbol"])
            position["last_price"] = current
            position["market_value"] = round(position["quantity"] * current, 8) if current else None
            position["unrealized_pnl"] = round((current - position["average_entry_price"]) * position["quantity"], 8) if current else None
        marked_value = sum(position["market_value"] or 0.0 for position in positions)
        account["equity_estimate"] = round(account["cash_balance"] + marked_value, 8)
        account["marked_position_value"] = round(marked_value, 8)
        account["mode"] = "PAPER_ONLY"
        account["quote_asset"] = QUOTE_ASSET
        for item in audit_rows:
            item["detail"] = json.loads(item.pop("detail_json"))
        return {
            "account": account,
            "positions": positions,
            "proposals": proposals,
            "fills": fills,
            "audit": audit_rows,
            "control": self.control(),
        }

    def create_proposal(self, signal: dict[str, Any], price: float, quote_budget: float) -> dict[str, Any]:
        if signal.get("action") != "BUY":
            raise ValueError("Only a BUY signal can create a v1 paper BUY proposal")
        price = _positive_number(price, "price")
        quote_budget = _positive_number(quote_budget, "quote_budget")
        hard_limit = _env_positive("BUDDY_PAPER_MAX_NOTIONAL_USDT", DEFAULT_MAX_NOTIONAL)
        if quote_budget > hard_limit:
            raise ValueError(f"quote_budget exceeds the configured maximum of {hard_limit:.2f} USDT")
        if self.control()["halted"]:
            raise PermissionError("Paper trading is stopped by the emergency stop")
        engine_signal = Signal(
            symbol=str(signal["symbol"]),
            action="BUY",
            fast_ema=float(signal["fast_ema"]),
            slow_ema=float(signal["slow_ema"]),
            reason=str(signal["reason"]),
        )
        proposal = build_proposal(
            engine_signal,
            price=price,
            quote_budget=quote_budget,
            max_notional=hard_limit,
            stop_fraction=0.02,
        )
        values = {
            "proposal_id": proposal.proposal_id,
            "symbol": proposal.symbol,
            "side": proposal.side,
            "quantity": proposal.quantity,
            "reference_price": proposal.reference_price,
            "stop_price": proposal.stop_price,
            "max_notional": min(quote_budget, hard_limit),
            "signal_reason": engine_signal.reason,
            "created_at": proposal.created_at,
            "expires_at": proposal.expires_at,
            "status": "PENDING",
        }
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                ctl = db.execute("SELECT halted FROM paper_control WHERE id=1").fetchone()
                if ctl["halted"]:
                    raise PermissionError("Paper trading is stopped by the emergency stop")
                db.execute(
                    """INSERT INTO paper_proposals
                    (proposal_id,symbol,side,quantity,reference_price,stop_price,max_notional,
                     signal_reason,created_at,expires_at,status)
                    VALUES (:proposal_id,:symbol,:side,:quantity,:reference_price,:stop_price,:max_notional,
                            :signal_reason,:created_at,:expires_at,:status)""",
                    values,
                )
                self._audit(db, "PROPOSAL_CREATED", {
                    "symbol": proposal.symbol,
                    "quantity": proposal.quantity,
                    "reference_price": proposal.reference_price,
                    "max_notional_usdt": values["max_notional"],
                    "stop_price": proposal.stop_price,
                    "execution_mode": "PAPER_ONLY",
                }, proposal.proposal_id)
                db.commit()
            except Exception:
                db.rollback()
                raise
        return values

    def approve_proposal(self, proposal_id: str) -> dict[str, Any]:
        now = utc_now()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT * FROM paper_proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
                if row is None:
                    raise KeyError("Proposal not found")
                if row["status"] != "PENDING":
                    raise PermissionError(f"Proposal is {row['status']}, not pending")
                if now >= datetime.fromisoformat(row["expires_at"]):
                    db.execute("UPDATE paper_proposals SET status='EXPIRED' WHERE proposal_id=?", (proposal_id,))
                    self._audit(db, "PROPOSAL_EXPIRED", {}, proposal_id)
                    db.commit()
                    raise PermissionError("Proposal has expired")
                ctl = db.execute("SELECT halted FROM paper_control WHERE id=1").fetchone()
                if ctl["halted"]:
                    raise PermissionError("Paper trading is stopped by the emergency stop")
                db.execute(
                    "UPDATE paper_proposals SET status='APPROVED' WHERE proposal_id=? AND status='PENDING'",
                    (proposal_id,),
                )
                self._audit(db, "OWNER_APPROVED_PAPER_PROPOSAL", {
                    "status": "APPROVED",
                    "execution_not_started": True,
                }, proposal_id)
                db.commit()
                return dict(db.execute("SELECT * FROM paper_proposals WHERE proposal_id=?", (proposal_id,)).fetchone())
            except Exception:
                if db.in_transaction:
                    db.rollback()
                raise

    def execute_proposal(self, proposal_id: str) -> dict[str, Any]:
        now = utc_now().isoformat()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                ctl = db.execute("SELECT halted FROM paper_control WHERE id=1").fetchone()
                if ctl["halted"]:
                    raise PermissionError("Paper trading is stopped by the emergency stop")
                row = db.execute("SELECT * FROM paper_proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
                if row is None:
                    raise KeyError("Proposal not found")
                if row["status"] != "APPROVED":
                    raise PermissionError("Proposal requires separate owner approval before paper execution")
                if utc_now() >= datetime.fromisoformat(row["expires_at"]):
                    db.execute("UPDATE paper_proposals SET status='EXPIRED' WHERE proposal_id=?", (proposal_id,))
                    self._audit(db, "PROPOSAL_EXPIRED", {}, proposal_id)
                    db.commit()
                    raise PermissionError("Proposal has expired")
                if db.execute("SELECT 1 FROM paper_fills WHERE proposal_id=?", (proposal_id,)).fetchone():
                    raise PermissionError("Proposal has already been executed")
                account = db.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
                quantity = float(row["quantity"])
                price = float(row["reference_price"])
                cost = quantity * price
                fee = round(cost * DEFAULT_FEE_RATE, 8)
                total = round(cost + fee, 8)
                if total > float(account["cash_balance"]):
                    raise ValueError("Insufficient paper USDT balance for this proposal")
                fill = {
                    "proposal_id": proposal_id,
                    "symbol": row["symbol"],
                    "side": "BUY",
                    "quantity": quantity,
                    "price": price,
                    "fee": fee,
                    "total": total,
                    "filled_at": now,
                    "execution_mode": "PAPER_ONLY",
                }
                old = db.execute("SELECT * FROM paper_positions WHERE symbol=?", (row["symbol"],)).fetchone()
                old_qty = float(old["quantity"]) if old else 0.0
                old_cost = old_qty * float(old["average_entry_price"]) if old else 0.0
                new_qty = old_qty + quantity
                average = (old_cost + cost) / new_qty
                db.execute(
                    """INSERT INTO paper_positions (symbol,quantity,average_entry_price,updated_at)
                    VALUES (?,?,?,?)
                    ON CONFLICT(symbol) DO UPDATE SET
                    quantity=excluded.quantity,average_entry_price=excluded.average_entry_price,updated_at=excluded.updated_at""",
                    (row["symbol"], new_qty, average, now),
                )
                db.execute(
                    "UPDATE paper_account SET cash_balance=?,updated_at=? WHERE id=1",
                    (round(float(account["cash_balance"]) - total, 8), now),
                )
                db.execute(
                    """INSERT INTO paper_fills
                    (proposal_id,symbol,side,quantity,price,fee,total,filled_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (proposal_id, row["symbol"], "BUY", quantity, price, fee, total, now),
                )
                db.execute("UPDATE paper_proposals SET status='FILLED' WHERE proposal_id=? AND status='APPROVED'", (proposal_id,))
                self._audit(db, "PAPER_FILL_RECORDED", fill, proposal_id)
                db.commit()
                return fill
            except Exception:
                db.rollback()
                raise

    def set_halted(self, halted: bool, reason: str) -> dict[str, Any]:
        now = utc_now().isoformat()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    "UPDATE paper_control SET halted=?,reason=?,updated_at=? WHERE id=1",
                    (1 if halted else 0, reason if halted else "", now),
                )
                self._audit(db, "EMERGENCY_STOP_ENGAGED" if halted else "PAPER_TRADING_RESUMED", {
                    "halted": halted,
                    "reason": reason if halted else "Owner resumed paper trading",
                })
                db.commit()
            except Exception:
                db.rollback()
                raise
        return self.control()
