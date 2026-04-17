from __future__ import annotations

import unittest

from tests.test_support import ROOT, temporary_workspace

from auto_stock_pool.backtest.engine import ReplayBacktestEngine
from auto_stock_pool.config.loader import load_app_config
from auto_stock_pool.data_ingest.local_file import (
    LocalCapitalFlowProvider,
    LocalTradingCalendarProvider,
    LocalVerificationImportProvider,
)
from auto_stock_pool.orchestration.pipeline import DailyPipeline


class TimeoutThenFallbackVerificationProvider:
    def __init__(self, config: object) -> None:
        self.fallback = LocalVerificationImportProvider(config)
        self.timeout_count = 0
        self.fallback_activated = False

    def get_verification_records(self, selection_trade_date: str, verification_session_date: str) -> list[dict]:
        try:
            self.timeout_count += 1
            raise TimeoutError("primary verification provider timed out")
        except TimeoutError:
            self.fallback_activated = True
            return self.fallback.get_verification_records(selection_trade_date, verification_session_date)


class TimeoutThenFallbackCapitalProvider:
    def __init__(self, config: object) -> None:
        self.fallback = LocalCapitalFlowProvider(config)
        self.timeout_count = 0
        self.fallback_activated = False

    def get_capital_flow(self, instruments: list[str], start_date: str, end_date: str) -> list[dict]:
        try:
            self.timeout_count += 1
            raise TimeoutError("primary capital provider timed out")
        except TimeoutError:
            self.fallback_activated = True
            return self.fallback.get_capital_flow(instruments, start_date, end_date)


class ProviderMockFallbackIntegrationTest(unittest.TestCase):
    def test_daily_pipeline_runs_with_timeout_then_fallback_verification_provider(self) -> None:
        with temporary_workspace() as workspace:
            config = load_app_config(workspace, "dev")
            pipeline = DailyPipeline(config)
            provider = TimeoutThenFallbackVerificationProvider(config)
            pipeline.verification_provider = provider

            result = pipeline.run(trade_date="2026-04-17", verification_session_date="2026-04-20")

        self.assertTrue(provider.fallback_activated)
        self.assertEqual(provider.timeout_count, 1)
        self.assertEqual(len(result.approved_candidates), 1)
        self.assertEqual(len(result.order_intents), 1)

    def test_backtest_runs_with_timeout_then_fallback_capital_provider(self) -> None:
        with temporary_workspace() as workspace:
            config = load_app_config(workspace, "dev")
            pipeline = DailyPipeline(config)
            capital_provider = TimeoutThenFallbackCapitalProvider(config)
            pipeline.capital_provider = capital_provider
            calendar_rows = LocalTradingCalendarProvider(config).get_calendar("2026-04-17", "2026-04-20")

            report = ReplayBacktestEngine(pipeline, calendar_rows).run(
                start_date="2026-04-17",
                end_date="2026-04-17",
            )

        self.assertTrue(capital_provider.fallback_activated)
        self.assertGreaterEqual(capital_provider.timeout_count, 1)
        self.assertEqual(report.summary["days"], 1)
        self.assertEqual(report.summary["approved_candidates"], 1)


if __name__ == "__main__":
    unittest.main()
