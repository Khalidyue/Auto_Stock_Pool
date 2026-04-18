from __future__ import annotations

import unittest

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.models.signals import build_alerts
from pratical_tools.tests.support import ROOT


class IntradaySignalTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_app_config(ROOT)
        self.gateway = MarketDataGateway(self.config, DataMode.FIXTURE)

    def test_snapshot_generation_and_alerts(self) -> None:
        bars = self.gateway.load_watchlist_intraday(["002463.SZ", "001309.SZ"], "2026-04-17", iteration=5)
        snapshots = self.gateway.build_intraday_snapshots(bars)
        alerts = build_alerts(snapshots, {}, self.config.intraday)
        by_symbol = {item.symbol: item for item in snapshots}

        self.assertEqual(len(snapshots), 2)
        self.assertTrue(by_symbol["001309.SZ"].local_breakout)
        self.assertTrue(by_symbol["002463.SZ"].board_state.is_approximate)
        self.assertGreater(len(alerts), 0)
        self.assertTrue(any(alert.event_type == "board_state_approximation" for alert in alerts))


if __name__ == "__main__":
    unittest.main()
