from datetime import datetime, timezone

import requests

from trading.buddy_trader.service import BinanceSpotClient


def make_kline(close_time, close):
    return [
        close_time - 60_000,
        str(close),
        str(close + 1),
        str(close - 1),
        str(close),
        "10",
        close_time,
        "1000",
        20,
        "4",
        "400",
        "0",
    ]


def test_spot_adapter_uses_server_closed_klines_and_real_response_fields(monkeypatch):
    client = BinanceSpotClient()
    server_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    closed_rows = [make_kline(server_ms - (30 - i) * 60_000, i + 1) for i in range(30)]
    open_row = make_kline(server_ms + 60_000, 10000)
    responses = {
        "/api/v3/time": {"serverTime": server_ms},
        "/api/v3/ticker/24hr": [{
            "symbol": "BTCUSDT",
            "lastPrice": "101.5",
            "priceChangePercent": "2.25",
            "volume": "123.4",
            "quoteVolume": "12500.0",
            "highPrice": "105",
            "lowPrice": "98",
            "closeTime": server_ms,
        }],
        "/api/v3/klines": closed_rows + [open_row],
    }
    calls = []

    def fake_get_json(path, params=None):
        calls.append((path, params))
        return responses[path]

    monkeypatch.setattr(client, "_get_json", fake_get_json)
    result = client.get_market_data(["BTCUSDT"], interval="15m")

    assert result["market_type"] == "SPOT"
    assert result["assets"][0]["last_price"] == 101.5
    assert result["assets"][0]["price_change_percent"] == 2.25
    assert result["assets"][0]["base_volume_24h"] == 123.4
    assert result["assets"][0]["quote_volume_24h"] == 12500.0
    assert result["signals"][0]["action"] == "BUY"
    assert result["signals"][0]["closed_candles"] == 30
    assert result["signals"][0]["last_closed_candle_at"] is not None
    assert all(path != "/api/v1/order" for path, _ in calls)


def test_spot_adapter_does_not_fabricate_data_when_binance_is_unavailable(monkeypatch):
    client = BinanceSpotClient()

    def unavailable(path, params=None):
        raise requests.Timeout("test timeout")

    monkeypatch.setattr(client, "_get_json", unavailable)
    result = client.get_market_data(["BTCUSDT"], interval="15m")

    assert result["assets"] == []
    assert result["signals"][0]["action"] == "UNAVAILABLE"
    assert result["errors"]
