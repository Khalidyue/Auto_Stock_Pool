from __future__ import annotations

import unittest

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.intraday_service import IntradayService
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.tests.support import read_json, read_jsonl, temporary_workspace


class IntradayServiceFixtureTest(unittest.TestCase):
    def test_fixture_intraday_service_generates_snapshots_alerts_and_summary(self) -> None:
        with temporary_workspace() as workspace:
            config = load_app_config(workspace)
            service = IntradayService(config, DataMode.FIXTURE, gateway=MarketDataGateway(config, DataMode.FIXTURE))
            result = service.monitor_once(
                symbols=list(config.watchlists["default_watchlist"][:2]),
                trade_date="2026-04-17",
                iteration=5,
            )

            self.assertEqual(len(result.snapshots), 2)
            self.assertGreater(len(result.alerts), 0)
            alerts_payload = read_jsonl(workspace / "pratical_tools" / "data" / "artifacts" / "intraday" / "intraday_alerts_20260417_fixture.jsonl")
            summary_payload = read_json(workspace / "pratical_tools" / "data" / "artifacts" / "intraday" / "intraday_summary_20260417_fixture.json")
            self.assertGreater(len(alerts_payload), 0)
            self.assertEqual(summary_payload["config_hash"], config.config_hash)


if __name__ == "__main__":
    unittest.main()
