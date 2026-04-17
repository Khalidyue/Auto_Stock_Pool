from __future__ import annotations

from typing import Any


def build_daily_summary(
    *,
    result: object,
    profile_name: str,
    config_hash: str,
    artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    manifest = getattr(result, "manifest")
    summary = {
        "job_name": "run-daily",
        "run_id": manifest.run_id,
        "trade_date": manifest.trade_date,
        "verification_session_date": manifest.verification_session_date,
        "profile_name": profile_name,
        "config_hash": config_hash,
        "status": manifest.status.value,
        "counts": dict(manifest.counts),
        "alerts": list(manifest.alerts),
        "stages": list(manifest.stages),
        "artifacts": artifacts,
    }
    summary["result_overview"] = {
        "provisional_candidates": len(getattr(result, "provisional_candidates", [])),
        "approved_candidates": len(getattr(result, "approved_candidates", [])),
        "pending_candidates": len(getattr(result, "pending_candidates", [])),
        "manual_review_candidates": len(getattr(result, "manual_review_candidates", [])),
        "paper_orders": len(getattr(result, "order_intents", [])),
        "broker_receipts": len(getattr(result, "broker_receipts", [])),
    }
    return summary


def build_backtest_summary(
    *,
    report: object,
    profile_name: str,
    config_hash: str,
    artifacts: list[dict[str, Any]],
    start_date: str,
    end_date: str,
    run_id: str,
) -> dict[str, Any]:
    return {
        "job_name": "run-backtest",
        "run_id": run_id,
        "start_date": start_date,
        "end_date": end_date,
        "profile_name": profile_name,
        "config_hash": config_hash,
        "summary": dict(getattr(report, "summary", {})),
        "days": list(getattr(report, "days", [])),
        "artifacts": artifacts,
    }
