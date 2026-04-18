from __future__ import annotations

import unittest

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.premarket_service import PremarketService
from pratical_tools.tests.support import read_json, temporary_workspace


class PremarketServiceFixtureTest(unittest.TestCase):
    def test_fixture_service_writes_artifacts_with_config_hash(self) -> None:
        with temporary_workspace() as workspace:
            config = load_app_config(workspace)
            service = PremarketService(config, DataMode.FIXTURE, gateway=MarketDataGateway(config, DataMode.FIXTURE))
            result = service.run("2026-04-17")

            self.assertGreaterEqual(len(result.candidates), 1)
            self.assertEqual(result.candidates[0].symbol, "002463.SZ")
            payload = read_json(workspace / "pratical_tools" / "data" / "artifacts" / "premarket" / "premarket_candidates_20260417_fixture.json")
            self.assertEqual(payload["config_hash"], config.config_hash)
            self.assertEqual(payload["data_mode"], "fixture")


if __name__ == "__main__":
    unittest.main()
