from __future__ import annotations

from pathlib import Path

from auto_stock_pool.backtest.engine import ReplayBacktestEngine
from auto_stock_pool.config.loader import load_app_config
from auto_stock_pool.orchestration.pipeline import DailyPipeline


def run_daily_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
):
    config = load_app_config(base_dir, profile)
    pipeline = DailyPipeline(config)
    return pipeline.run(trade_date=trade_date, verification_session_date=verification_session_date)


def run_backtest_job(
    base_dir: str | Path,
    profile: str,
    start_date: str,
    end_date: str,
):
    config = load_app_config(base_dir, profile)
    pipeline = DailyPipeline(config)
    calendar_rows = pipeline.calendar_provider.get_calendar(start_date, "9999-12-31")
    engine = ReplayBacktestEngine(pipeline, calendar_rows)
    report = engine.run(start_date=start_date, end_date=end_date)
    backtest_path = config.path(config.system.paths.backtests_dir) / f"backtest_{start_date.replace('-', '')}_{end_date.replace('-', '')}.json"
    pipeline.store.write_json(backtest_path, report)
    return report
