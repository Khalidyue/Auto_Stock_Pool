from __future__ import annotations

import unittest

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.tests.support import ROOT


class MarketDataFixtureTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_app_config(ROOT)
        self.gateway = MarketDataGateway(self.config, DataMode.FIXTURE)

    def test_daily_bar_mapping_normalizes_symbols_and_percentages(self) -> None:
        bars = self.gateway.load_daily_bars(["002463.SZ"], "2026-04-17", lookback_days=10)
        latest = bars[-1]

        self.assertEqual(latest.symbol, "002463.SZ")
        self.assertAlmostEqual(latest.turnover_rate or 0.0, 5.2, places=3)
        self.assertAlmostEqual(latest.pct_chg or 0.0, 3.4, places=3)
        self.assertAlmostEqual(latest.volume_ratio or 0.0, 2.1, places=3)

    def test_financial_snapshots_mark_missing_symbols_fail_closed(self) -> None:
        snapshots = self.gateway.load_financial_snapshots(["002463.SZ", "999999.SZ"], "2026-04-17")
        by_symbol = {item.symbol: item for item in snapshots}

        self.assertFalse(by_symbol["002463.SZ"].is_missing)
        self.assertTrue(by_symbol["999999.SZ"].is_missing)

    def test_intraday_fixture_iteration_progresses_over_time(self) -> None:
        first = self.gateway.load_watchlist_intraday(["002463.SZ"], "2026-04-17", iteration=0)
        later = self.gateway.load_watchlist_intraday(["002463.SZ"], "2026-04-17", iteration=2)

        self.assertLess(len(first), len(later))


if __name__ == "__main__":
    unittest.main()
