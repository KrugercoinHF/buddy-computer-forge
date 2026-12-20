from fastapi.testclient import TestClient

from trading.buddy_trader import api
from buddy.ui_app import app


class FakeMarketClient:
    def get_market_data(self, symbols, interval="15m"):
        assets = [
            {
                "symbol": symbol,
                "last_price": 100.0,
                "price_change_percent": 1.25,
                "base_volume_24h": 1000.0,
                "quote_volume_24h": 100000.0,
                "high_24h": 105.0,
                "low_24h": 95.0,
                "data_timestamp": "2026-12-08T10:00:00+00:00",
                "received_at": "2026-12-08T10:00:01+00:00",
                "age_seconds": 1.0,
                "stale": False,
                "source": "Binance Spot REST /api/v3/ticker/24hr",
                "market_type": "SPOT",
            }
            for symbol in symbols
        ]
        signals = [
            {
                "symbol": symbol,
                "action": "BUY" if symbol == "BTCUSDT" else "HOLD",
                "fast_ema": 101.0,
                "slow_ema": 100.0,
                "reason": "Closed-candle EMA9 is above EMA21",
                "interval": interval,
                "closed_candles": 80,
                "last_closed_candle_at": "2026-12-08T09:45:00+00:00",
                "source": "Binance Spot REST /api/v3/klines",
                "status": "READY",
            }
            for symbol in symbols
        ]
        return {
            "exchange": "BINANCE",
            "market_type": "SPOT",
            "source": "https://data-api.binance.vision",
            "server_time": "2026-12-08T10:00:00+00:00",
            "received_at": "2026-12-08T10:00:01+00:00",
            "assets": assets,
            "signals": signals,
            "errors": [],
        }


def setup_client(monkeypatch, tmp_path):
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-token")
    monkeypatch.setenv("BUDDY_TRADING_DB_PATH", str(tmp_path / "paper.sqlite3"))
    monkeypatch.setenv("BUDDY_PAPER_STARTING_USDT", "1000")
    monkeypatch.setattr(api, "get_market_client", lambda: FakeMarketClient())
    monkeypatch.setattr(api, "get_store", lambda: api.TradingStore())
    return TestClient(app)


def auth():
    return {"Authorization": "Bearer test-owner-token"}


def test_dashboard_route_and_public_health_are_hard_paper_only(monkeypatch, tmp_path):
    client = setup_client(monkeypatch, tmp_path)
    page = client.get("/trading")
    health = client.get("/api/trading/health")
    assert page.status_code == 200
    assert "Binance Spot watchlist" in page.text
    assert "PAPER_ONLY" in page.text
    assert "localStorage" not in page.text
    assert health.status_code == 200
    assert health.json()["live_orders_enabled"] is False
    assert health.json()["futures_enabled"] is False
    assert health.json()["withdrawals_enabled"] is False


def test_owner_auth_is_required_for_market_and_account_data(monkeypatch, tmp_path):
    client = setup_client(monkeypatch, tmp_path)
    assert client.get("/api/trading/overview").status_code == 401
    assert client.get("/api/trading/overview", headers=auth()).status_code == 200


def test_approval_does_not_execute_and_execution_is_separate_and_idempotent(monkeypatch, tmp_path):
    client = setup_client(monkeypatch, tmp_path)
    created = client.post(
        "/api/trading/proposals",
        headers=auth(),
        json={"symbol": "BTCUSDT", "interval": "15m", "quote_budget": 20},
    )
    assert created.status_code == 200
    proposal_id = created.json()["proposal"]["proposal_id"]

    bad_approval = client.post(
        f"/api/trading/proposals/{proposal_id}/approve",
        headers=auth(),
        json={"confirmation": "approve"},
    )
    assert bad_approval.status_code == 403

    approved = client.post(
        f"/api/trading/proposals/{proposal_id}/approve",
        headers=auth(),
        json={"confirmation": "APPROVE PAPER TRADE"},
    )
    assert approved.status_code == 200
    assert approved.json()["execution_started"] is False
    overview_after_approval = client.get("/api/trading/overview", headers=auth()).json()
    assert overview_after_approval["proposals"][0]["status"] == "APPROVED"
    assert overview_after_approval["fills"] == []

    bad_execute = client.post(
        f"/api/trading/proposals/{proposal_id}/execute",
        headers=auth(),
        json={"confirmation": "not it"},
    )
    assert bad_execute.status_code == 403

    executed = client.post(
        f"/api/trading/proposals/{proposal_id}/execute",
        headers=auth(),
        json={"confirmation": "EXECUTE PAPER TRADE"},
    )
    assert executed.status_code == 200
    assert executed.json()["exchange_order_sent"] is False
    assert executed.json()["fill"]["execution_mode"] == "PAPER_ONLY"

    duplicate = client.post(
        f"/api/trading/proposals/{proposal_id}/execute",
        headers=auth(),
        json={"confirmation": "EXECUTE PAPER TRADE"},
    )
    assert duplicate.status_code == 409

    overview = client.get("/api/trading/overview", headers=auth()).json()
    assert overview["proposals"][0]["status"] == "FILLED"
    assert len(overview["fills"]) == 1
    assert len(overview["positions"]) == 1
    assert overview["account"]["cash_balance"] < 1000
    assert any(event["event_type"] == "OWNER_APPROVED_PAPER_PROPOSAL" for event in overview["audit"])
    assert any(event["event_type"] == "PAPER_FILL_RECORDED" for event in overview["audit"])
    assert any(event["event_type"] == "OWNER_APPROVAL_DENIED" for event in overview["audit"])
    assert any(event["event_type"] == "PAPER_EXECUTION_DENIED" for event in overview["audit"])


def test_emergency_stop_blocks_new_proposals_until_owner_resumes(monkeypatch, tmp_path):
    client = setup_client(monkeypatch, tmp_path)
    stopped = client.post(
        "/api/trading/control/stop",
        headers=auth(),
        json={"halted": True, "confirmation": "STOP PAPER TRADING"},
    )
    assert stopped.status_code == 200
    assert stopped.json()["control"]["halted"] is True

    blocked = client.post(
        "/api/trading/proposals",
        headers=auth(),
        json={"symbol": "BTCUSDT", "quote_budget": 20},
    )
    assert blocked.status_code == 423

    resumed = client.post(
        "/api/trading/control/stop",
        headers=auth(),
        json={"halted": False, "confirmation": "RESUME PAPER TRADING"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["control"]["halted"] is False


def test_api_rejects_unlisted_symbols_and_extra_fields(monkeypatch, tmp_path):
    client = setup_client(monkeypatch, tmp_path)
    unsupported = client.post(
        "/api/trading/proposals",
        headers=auth(),
        json={"symbol": "DOGEUSDT", "quote_budget": 10},
    )
    assert unsupported.status_code == 422
    extra = client.post(
        "/api/trading/proposals",
        headers=auth(),
        json={"symbol": "BTCUSDT", "quote_budget": 10, "live": True},
    )
    assert extra.status_code == 422

def test_forge_root_links_to_trading_dashboard(monkeypatch, tmp_path):
    monkeypatch.setenv("BUDDY_OWNER_TOKEN", "test-owner-token")
    monkeypatch.setenv("BUDDY_DB_PATH", str(tmp_path / "forge.sqlite3"))
    monkeypatch.setenv("BUDDY_TRADING_DB_PATH", str(tmp_path / "paper.sqlite3"))
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert 'href="/trading"' in response.text
    assert "Open Buddy Trading Bot" in response.text
