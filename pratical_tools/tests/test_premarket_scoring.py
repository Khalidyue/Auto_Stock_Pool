from __future__ import annotations

import unittest

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.models.scoring import (
    combine_weighted_scores,
    score_capital_block,
    score_performance_block,
    score_technical_block,
)
from pratical_tools.tests.support import ROOT


class PremarketScoringTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_app_config(ROOT)
        self.gateway = MarketDataGateway(self.config, DataMode.FIXTURE)

    def test_fixture_candidate_scores_have_expected_reasons(self) -> None:
        bars = self.gateway.load_daily_bars(["002463.SZ"], "2026-04-17", lookback_days=30)
        financial = self.gateway.load_financial_snapshots(["002463.SZ"], "2026-04-17")[0]
        capital = self.gateway.load_capital_snapshots(["002463.SZ"], "2026-04-17")[0]

        performance_score, performance_selected, performance_rejected = score_performance_block(
            financial,
            self.config.premarket["performance"],
        )
        technical_score, technical_selected, technical_rejected = score_technical_block(
            bars,
            self.config.premarket["technical"],
        )
        capital_score, capital_selected, capital_rejected = score_capital_block(
            capital,
            self.config.premarket["capital"],
        )

        self.assertGreater(performance_score, 0.0)
        self.assertIn("close_above_ma5", technical_selected)
        self.assertIn("bull_stack", technical_selected)
        self.assertIn("northbound_bonus", capital_selected)
        self.assertEqual(performance_rejected, [])
        self.assertEqual(technical_rejected, [])
        self.assertEqual(capital_rejected, [])

        total = combine_weighted_scores(
            performance_score,
            technical_score,
            capital_score,
            self.config.premarket["weights"],
        )
        self.assertGreater(total, 0.0)

    def test_profit_quality_flag_rejects_candidate(self) -> None:
        financial = self.gateway.load_financial_snapshots(["300458.SZ"], "2026-04-17")[0]
        score, _, rejected = score_performance_block(financial, self.config.premarket["performance"])

        self.assertEqual(score, 0.0)
        self.assertIn("non_recurring_dominant", rejected)


if __name__ == "__main__":
    unittest.main()
