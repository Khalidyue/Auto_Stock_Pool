from __future__ import annotations

from pathlib import Path

from auto_stock_pool.backtest.engine import ReplayBacktestEngine
from auto_stock_pool.config.loader import load_app_config
from auto_stock_pool.orchestration.pipeline import DailyPipeline
from auto_stock_pool.runtime.registry import RuntimeRegistry
from auto_stock_pool.runtime.reporting import build_backtest_summary, build_daily_summary
from auto_stock_pool.storage.factory import build_artifact_store


def run_daily_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = (
        f"run-daily:{profile}:{trade_date}:{verification_session_date or 'no_verification'}:{config.config_hash}"
    )
    ticket = registry.start_run(
        "run-daily",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    store.bind_context(
        job_name="run-daily",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    pipeline = DailyPipeline(config, store=store)
    try:
        result = pipeline.run(trade_date=trade_date, verification_session_date=verification_session_date)
        store.bind_run_id(result.manifest.run_id)
        store.flush_catalog()
        summary = build_daily_summary(
            result=result,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
        )
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"run-daily_{trade_date}_{verification_session_date or 'no_verification'}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(
                f"run-daily_{trade_date}_{verification_session_date or 'no_verification'}",
                summary,
            )
        registry.complete_run(
            ticket,
            status=result.manifest.status.value,
            run_id=result.manifest.run_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return result
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def run_backtest_job(
    base_dir: str | Path,
    profile: str,
    start_date: str,
    end_date: str,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = f"run-backtest:{profile}:{start_date}:{end_date}:{config.config_hash}"
    ticket = registry.start_run(
        "run-backtest",
        logical_run_key,
        start_date=start_date,
        end_date=end_date,
    )
    store.bind_context(
        job_name="run-backtest",
        logical_run_key=logical_run_key,
        run_id=ticket.ticket_id,
        ticket_id=ticket.ticket_id,
        start_date=start_date,
        end_date=end_date,
    )
    pipeline = DailyPipeline(config, store=store)
    try:
        calendar_rows = pipeline.calendar_provider.get_calendar(start_date, "9999-12-31")
        engine = ReplayBacktestEngine(pipeline, calendar_rows)
        report = engine.run(start_date=start_date, end_date=end_date)
        backtest_path = config.path(config.system.paths.backtests_dir) / (
            f"backtest_{start_date.replace('-', '')}_{end_date.replace('-', '')}.json"
        )
        pipeline.store.write_json(backtest_path, report)
        store.flush_catalog()
        summary = build_backtest_summary(
            report=report,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
            start_date=start_date,
            end_date=end_date,
            run_id=ticket.ticket_id,
        )
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"run-backtest_{start_date}_{end_date}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(
                f"run-backtest_{start_date}_{end_date}",
                summary,
            )
        registry.complete_run(
            ticket,
            status="succeeded",
            run_id=ticket.ticket_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return report
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise
