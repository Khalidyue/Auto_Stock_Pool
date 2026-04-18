from __future__ import annotations

import unittest

from tests.test_support import ROOT  # noqa: F401

from auto_stock_pool.gate.announcement_hard_gate import AnnouncementHardGate


class AnnouncementHardGateUnitTest(unittest.TestCase):
    def test_empty_rows_block_all_symbols(self) -> None:
        gate = AnnouncementHardGate()
        decision = gate.evaluate([], symbols=["SZSE.002463", "SZSE.300037"], trade_date="2026-04-17")

        self.assertTrue(decision.block_all)
        self.assertEqual(decision.trusted_rows, [])
        self.assertIn("ANNOUNCEMENTS_PROVIDER_EMPTY", decision.block_all_reason_codes)
        self.assertIn("ANNOUNCEMENTS_PROVIDER_EMPTY", decision.reasons_for_symbol("SZSE.002463"))

    def test_conflicting_effective_trade_date_blocks_symbol(self) -> None:
        gate = AnnouncementHardGate()
        rows = [
            {
                "symbol": "SZSE.002463",
                "announcement_type": "earnings_forecast",
                "publish_ts": "2026-04-17T08:00:00",
                "report_period": "2026Q1",
                "effective_trade_date": "2026-04-17",
            },
            {
                "symbol": "SZSE.002463",
                "announcement_type": "earnings_forecast",
                "publish_ts": "2026-04-17T08:01:00",
                "report_period": "2026Q1",
                "effective_trade_date": "2026-04-18",
            },
            {
                "symbol": "SZSE.300037",
                "announcement_type": "earnings_forecast",
                "publish_ts": "2026-04-17T08:00:00",
                "report_period": "2026Q1",
                "effective_trade_date": "2026-04-17",
            },
        ]

        decision = gate.evaluate(rows, symbols=["SZSE.002463", "SZSE.300037"], trade_date="2026-04-17")

        self.assertFalse(decision.block_all)
        self.assertIn("ANNOUNCEMENT_CONFLICTING_EFFECTIVE_TRADE_DATE", decision.reasons_for_symbol("SZSE.002463"))
        trusted_symbols = {row["symbol"] for row in decision.trusted_rows}
        self.assertIn("SZSE.300037", trusted_symbols)
        self.assertNotIn("SZSE.002463", trusted_symbols)


if __name__ == "__main__":
    unittest.main()
