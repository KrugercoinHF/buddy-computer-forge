"""FastAPI routes for the Buddy paper-trading dashboard.

Every state-changing route is protected by the Forge owner-token dependency.
Approval and execution are distinct requests with separate confirmation phrases.
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from buddy.main import require_owner_token

from .service import (
    BinanceSpotClient,
    INTERVALS,
    SYMBOLS,
    TradingStore,
)

api_router = APIRouter(prefix="/api/trading", tags=["Buddy Trading Bot"])
dashboard_router = APIRouter()
DASHBOARD_PATH = Path(__file__).with_name("dashboard.html")

SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
}


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProposalRequest(StrictRequest):
    symbol: Literal["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]
    interval: Literal["15m", "1h", "4h"] = "15m"
    quote_budget: float = Field(default=50.0, gt=0, le=100)


class ConfirmationRequest(StrictRequest):
    confirmation: str = Field(min_length=5, max_length=40, strict=True)


class StopRequest(StrictRequest):
    halted: bool = Field(strict=True)
    confirmation: str = Field(min_length=5, max_length=40)


def get_store() -> TradingStore:
    return TradingStore()


def get_market_client() -> BinanceSpotClient:
    return BinanceSpotClient()


def _owner() -> None:
    """Marker dependency used by the routes; auth is delegated to Forge."""
    return None


@dashboard_router.get("/trading", response_class=HTMLResponse)
def trading_dashboard() -> HTMLResponse:
    return HTMLResponse(
        content=DASHBOARD_PATH.read_text(encoding="utf-8"),
        headers=SECURITY_HEADERS,
    )


@api_router.get("/health")
def trading_health() -> dict[str, object]:
    return {
        "status": "ok",
        "execution_mode": "PAPER_ONLY",
        "market_data": "Binance Spot public data only",
        "live_orders_enabled": False,
        "futures_enabled": False,
        "withdrawals_enabled": False,
        "owner_auth_required_for_data_and_actions": True,
    }


@api_router.get("/overview")
def trading_overview(_: None = Depends(require_owner_token)) -> dict:
    market = get_market_client().get_market_data(SYMBOLS, interval="15m")
    prices = {item["symbol"]: item["last_price"] for item in market["assets"]}
    ledger = get_store().account_overview(prices)
    ready_signals = {item["symbol"]: item for item in market["signals"]}
    return {
        "execution_mode": "PAPER_ONLY",
        "exchange": "BINANCE",
        "market_type": "SPOT",
        "market_source": market["source"],
        "market_server_time": market["server_time"],
        "market_received_at": market["received_at"],
        "market_status": "LIVE" if len(market["assets"]) == len(SYMBOLS) and not market["errors"] else "DEGRADED",
        "assets": market["assets"],
        "signals": [ready_signals[symbol] for symbol in SYMBOLS if symbol in ready_signals],
        "errors": market["errors"],
        "account": ledger["account"],
        "positions": ledger["positions"],
        "proposals": ledger["proposals"],
        "fills": ledger["fills"],
        "audit": ledger["audit"],
        "control": ledger["control"],
    }


@api_router.post("/proposals")
def create_paper_proposal(
    request: ProposalRequest,
    _: None = Depends(require_owner_token),
) -> dict:
    try:
        market = get_market_client().get_market_data([request.symbol], interval=request.interval)
        asset = next((row for row in market["assets"] if row["symbol"] == request.symbol), None)
        signal = next((row for row in market["signals"] if row["symbol"] == request.symbol), None)
        if asset is None:
            raise HTTPException(status_code=503, detail="Live Binance Spot ticker is unavailable; no proposal created")
        if asset["stale"]:
            raise HTTPException(status_code=409, detail="Market data is stale; refresh before creating a proposal")
        if signal is None or signal.get("status") != "READY":
            raise HTTPException(status_code=409, detail="Closed-candle EMA signal is unavailable; no proposal created")
        if signal["action"] != "BUY":
            raise HTTPException(status_code=409, detail=f"Signal is {signal['action']}; this v1 module only creates long Spot BUY proposals")
        proposal = get_store().create_proposal(signal, asset["last_price"], request.quote_budget)
        return {
            "proposal": proposal,
            "execution_mode": "PAPER_ONLY",
            "execution_started": False,
        }
    except HTTPException as exc:
        get_store().record_action_outcome("PROPOSAL_REJECTED", action="CREATE_PAPER_PROPOSAL", outcome="rejected", reason_code=f"http_{exc.status_code}")
        raise
    except PermissionError as exc:
        get_store().record_action_outcome("PROPOSAL_REJECTED", action="CREATE_PAPER_PROPOSAL", outcome="blocked", reason_code="emergency_stop")
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    except (ValueError, KeyError) as exc:
        get_store().record_action_outcome("PROPOSAL_REJECTED", action="CREATE_PAPER_PROPOSAL", outcome="rejected", reason_code="invalid_proposal_input")
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.post("/proposals/{proposal_id}/approve")
def approve_paper_proposal(
    proposal_id: str,
    request: ConfirmationRequest,
    _: None = Depends(require_owner_token),
) -> dict:
    if request.confirmation != "APPROVE PAPER TRADE":
        get_store().record_action_outcome("OWNER_APPROVAL_DENIED", action="APPROVE_PAPER_PROPOSAL", outcome="denied", proposal_id=proposal_id, reason_code="confirmation_mismatch")
        raise HTTPException(status_code=403, detail="Exact confirmation required: APPROVE PAPER TRADE")
    if not proposal_id or len(proposal_id) > 64 or not proposal_id.isalnum():
        raise HTTPException(status_code=400, detail="Invalid proposal ID")
    try:
        proposal = get_store().approve_proposal(proposal_id)
        return {
            "proposal": proposal,
            "approved": True,
            "execution_started": False,
            "next_step": "A separate owner action is required to execute this paper proposal.",
        }
    except KeyError as exc:
        get_store().record_action_outcome("OWNER_APPROVAL_FAILED", action="APPROVE_PAPER_PROPOSAL", outcome="failed", proposal_id=proposal_id, reason_code="proposal_not_found")
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        get_store().record_action_outcome("OWNER_APPROVAL_FAILED", action="APPROVE_PAPER_PROPOSAL", outcome="blocked", proposal_id=proposal_id, reason_code="state_or_safety_gate")
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@api_router.post("/proposals/{proposal_id}/execute")
def execute_paper_proposal(
    proposal_id: str,
    request: ConfirmationRequest,
    _: None = Depends(require_owner_token),
) -> dict:
    if request.confirmation != "EXECUTE PAPER TRADE":
        get_store().record_action_outcome("PAPER_EXECUTION_DENIED", action="EXECUTE_PAPER_PROPOSAL", outcome="denied", proposal_id=proposal_id, reason_code="confirmation_mismatch")
        raise HTTPException(status_code=403, detail="Exact confirmation required: EXECUTE PAPER TRADE")
    if not proposal_id or len(proposal_id) > 64 or not proposal_id.isalnum():
        raise HTTPException(status_code=400, detail="Invalid proposal ID")
    try:
        fill = get_store().execute_proposal(proposal_id)
        return {
            "fill": fill,
            "executed": True,
            "execution_mode": "PAPER_ONLY",
            "exchange_order_sent": False,
        }
    except KeyError as exc:
        get_store().record_action_outcome("PAPER_EXECUTION_FAILED", action="EXECUTE_PAPER_PROPOSAL", outcome="failed", proposal_id=proposal_id, reason_code="proposal_not_found")
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        get_store().record_action_outcome("PAPER_EXECUTION_FAILED", action="EXECUTE_PAPER_PROPOSAL", outcome="blocked", proposal_id=proposal_id, reason_code="state_or_safety_gate")
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        get_store().record_action_outcome("PAPER_EXECUTION_FAILED", action="EXECUTE_PAPER_PROPOSAL", outcome="failed", proposal_id=proposal_id, reason_code="paper_balance_or_validation")
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@api_router.post("/control/stop")
def control_paper_trading(
    request: StopRequest,
    _: None = Depends(require_owner_token),
) -> dict:
    required = "STOP PAPER TRADING" if request.halted else "RESUME PAPER TRADING"
    if request.confirmation != required:
        get_store().record_action_outcome("CONTROL_ACTION_DENIED", action="STOP_PAPER_TRADING" if request.halted else "RESUME_PAPER_TRADING", outcome="denied", reason_code="confirmation_mismatch")
        raise HTTPException(status_code=403, detail=f"Exact confirmation required: {required}")
    control = get_store().set_halted(request.halted, "Owner emergency stop" if request.halted else "")
    return {
        "control": control,
        "execution_mode": "PAPER_ONLY",
        "exchange_orders_possible": False,
    }


api_router.get("/health").__doc__ = "Non-sensitive service status; reports the enforced paper-only boundary."
