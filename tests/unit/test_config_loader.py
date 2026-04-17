from __future__ import annotations

import unittest

from tests.test_support import ROOT

from auto_stock_pool.config.loader import load_app_config


class ConfigLoaderTest(unittest.TestCase):
    def test_load_config_and_validate_execution_guard(self) -> None:
        config = load_app_config(ROOT, "dev")
        self.assertEqual(config.execution.mode, "paper")
        self.assertFalse(config.execution.enable_live_trading)
        self.assertTrue(config.config_hash)
        self.assertEqual(config.strategy.performance.min_net_profit_yoy_lower, 0.50)


if __name__ == "__main__":
    unittest.main()
