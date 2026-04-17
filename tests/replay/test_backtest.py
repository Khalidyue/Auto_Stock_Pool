from __future__ import annotations

import unittest

from tests.test_support import ROOT

from auto_stock_pool.app.jobs import run_backtest_job


class BacktestReplayTest(unittest.TestCase):
    def test_replay_backtest_summary(self) -> None:
        report = run_backtest_job(
            base_dir=ROOT,
            profile="dev",
            start_date="2026-04-17",
            end_date="2026-04-17",
        )
        self.assertEqual(report.summary["days"], 1)
        self.assertEqual(report.summary["approved_candidates"], 1)
        self.assertEqual(report.summary["paper_orders"], 1)


if __name__ == "__main__":
    unittest.main()
