import tempfile
import unittest
from pathlib import Path

from trading.buddy_trader.engine import (
    ApprovalGateway, Candle, PaperBroker, build_proposal, generate_signal
)


class TradingSafetyTests(unittest.TestCase):
    def test_signal_uses_closed_candles(self):
        candles = [Candle(float(i), closed=True) for i in range(1, 30)]
        candles.append(Candle(10000.0, closed=False))
        signal = generate_signal("BTCUSDT", candles)
        self.assertEqual(signal.action, "BUY")

    def test_approval_requires_exact_phrase_and_is_single_use(self):
        candles = [Candle(float(i)) for i in range(1, 30)]
        proposal = build_proposal(generate_signal("BTCUSDT", candles),
                                  price=100, quote_budget=50, max_notional=50)
        gateway = ApprovalGateway()
        with self.assertRaises(PermissionError):
            gateway.approve(proposal, "yes")
        token = gateway.approve(proposal, "APPROVE PAPER TRADE")
        with tempfile.TemporaryDirectory() as directory:
            broker = PaperBroker(str(Path(directory) / "audit.jsonl"))
            broker.execute(proposal, token, gateway, starting_quote_balance=100)
            with self.assertRaises(PermissionError):
                broker.execute(proposal, token, gateway, starting_quote_balance=100)

    def test_approval_cannot_be_reused_for_modified_proposal(self):
        candles = [Candle(float(i)) for i in range(1, 30)]
        proposal = build_proposal(generate_signal("BTCUSDT", candles),
                                  price=100, quote_budget=50, max_notional=50)
        gateway = ApprovalGateway()
        token = gateway.approve(proposal, "APPROVE PAPER TRADE")
        changed = type(proposal)(**{**proposal.__dict__, "quantity": proposal.quantity * 2})
        with self.assertRaises(PermissionError):
            gateway.consume(changed, token)


if __name__ == "__main__":
    unittest.main()
