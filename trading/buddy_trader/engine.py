"""Transparent signal, risk, approval and paper-execution primitives.

No network calls or live exchange order methods are implemented here.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Candle:
    close: float
    closed: bool = True


@dataclass(frozen=True)
class Signal:
    symbol: str
    action: str
    fast_ema: float
    slow_ema: float
    reason: str


@dataclass(frozen=True)
class Proposal:
    proposal_id: str
    symbol: str
    side: str
    quantity: float
    reference_price: float
    stop_price: float
    created_at: str
    expires_at: str
    status: str = "PENDING"


def ema(values: Iterable[float], period: int) -> float:
    values = list(values)
    if period < 2 or len(values) < period:
        raise ValueError("Not enough values for EMA period")
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result


def generate_signal(symbol: str, candles: Iterable[Candle],
                    fast_period: int = 9, slow_period: int = 21) -> Signal:
    closes = [c.close for c in candles if c.closed]
    if fast_period >= slow_period:
        raise ValueError("fast_period must be smaller than slow_period")
    fast = ema(closes, fast_period)
    slow = ema(closes, slow_period)
    action = "BUY" if fast > slow else "SELL" if fast < slow else "HOLD"
    return Signal(symbol, action, fast, slow,
                  f"Closed-candle EMA{fast_period}={fast:.8f}; EMA{slow_period}={slow:.8f}")


def build_proposal(signal: Signal, *, price: float, quote_budget: float,
                   max_notional: float, stop_fraction: float = 0.02) -> Proposal:
    if signal.action != "BUY":
        raise ValueError("Only BUY signals can create v1 paper proposals")
    if min(price, quote_budget, max_notional, stop_fraction) <= 0 or stop_fraction >= 1:
        raise ValueError("All sizing and price inputs must be positive")
    notional = min(quote_budget, max_notional)
    quantity = notional / price
    now = datetime.now(timezone.utc)
    return Proposal(
        proposal_id=secrets.token_hex(8), symbol=signal.symbol, side="BUY",
        quantity=quantity, reference_price=price,
        stop_price=price * (1 - stop_fraction),
        created_at=now.isoformat(),
        expires_at=(now + timedelta(minutes=5)).isoformat(),
    )


class ApprovalGateway:
    """Issues single-use, short-lived approvals bound to an exact proposal."""
    def __init__(self):
        self._approved: dict[str, str] = {}

    @staticmethod
    def fingerprint(proposal: Proposal) -> str:
        payload = json.dumps(asdict(proposal), sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()

    def approve(self, proposal: Proposal, owner_confirmation: str) -> str:
        if owner_confirmation != "APPROVE PAPER TRADE":
            raise PermissionError("Exact owner confirmation required")
        if proposal.status != "PENDING":
            raise PermissionError("Proposal is not pending")
        if datetime.now(timezone.utc) >= datetime.fromisoformat(proposal.expires_at):
            raise PermissionError("Proposal expired")
        token = secrets.token_urlsafe(24)
        self._approved[token] = self.fingerprint(proposal)
        return token

    def consume(self, proposal: Proposal, token: str) -> None:
        expected = self._approved.pop(token, None)
        if datetime.now(timezone.utc) >= datetime.fromisoformat(proposal.expires_at):
            raise PermissionError("Proposal expired")
        if not expected or not secrets.compare_digest(expected, self.fingerprint(proposal)):
            raise PermissionError("Missing, reused, or mismatched approval")


class PaperBroker:
    """Local simulated fills only. It cannot connect to an exchange."""
    def __init__(self, audit_path: str = "buddy-trading-audit.jsonl"):
        self.audit_path = Path(audit_path)
        self.cash: dict[str, float] = {}
        self.positions: dict[str, float] = {}

    def execute(self, proposal: Proposal, token: str, gateway: ApprovalGateway,
                *, starting_quote_balance: float, fee_rate: float = 0.001) -> dict:
        if starting_quote_balance < 0 or fee_rate < 0:
            raise ValueError("Balance and fee rate cannot be negative")
        gateway.consume(proposal, token)
        if proposal.side != "BUY" or proposal.status != "PENDING":
            raise ValueError("Unsupported paper order")
        cost = proposal.quantity * proposal.reference_price
        fee = cost * fee_rate
        if cost + fee > starting_quote_balance:
            raise ValueError("Paper balance insufficient")
        fill = {
            "mode": "PAPER", "proposal_id": proposal.proposal_id,
            "symbol": proposal.symbol, "side": proposal.side,
            "quantity": proposal.quantity, "price": proposal.reference_price,
            "fee": fee, "total": cost + fee, "filled_at": datetime.now(timezone.utc).isoformat(),
        }
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(fill, sort_keys=True) + "\\n")
        return fill
