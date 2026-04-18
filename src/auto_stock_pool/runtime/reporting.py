from __future__ import annotations

from typing import Any


def build_daily_summary(
    *,
    result: object,
    profile_name: str,
    config_hash: str,
    artifacts: list[dict[str, Any]],
    provider_health: dict[str, Any] | None = None,
    review_summary: dict[str, Any] | None = None,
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
    summary["provider_health"] = provider_health or {}
    summary["review_summary"] = review_summary or {}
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


def build_premarket_seed_summary(
    *,
    seed_result: object,
    profile_name: str,
    config_hash: str,
    artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    session_seed = getattr(seed_result, "session_seed")
    daily_result = getattr(seed_result, "daily_result")
    return {
        "job_name": "build-premarket-seed",
        "run_id": session_seed.run_id,
        "trade_date": session_seed.trade_date,
        "verification_session_date": session_seed.verification_session_date,
        "profile_name": profile_name,
        "config_hash": config_hash,
        "seed_source": session_seed.seed_source,
        "seed_summary": dict(session_seed.summary),
        "premarket_status": daily_result.manifest.status.value,
        "provider_health": dict(session_seed.provider_health),
        "artifacts": artifacts,
    }


def build_intraday_summary(
    *,
    result: object,
    profile_name: str,
    config_hash: str,
    artifacts: list[dict[str, Any]],
    event_path: str | None = None,
) -> dict[str, Any]:
    manifest = getattr(result, "manifest")
    return {
        "job_name": "run-intraday-session",
        "run_id": manifest.run_id,
        "trade_date": manifest.trade_date,
        "profile_name": profile_name,
        "config_hash": config_hash,
        "status": manifest.status.value,
        "counts": dict(manifest.counts),
        "alerts": list(manifest.alerts),
        "stages": list(manifest.stages),
        "event_path": event_path,
        "source_mode": getattr(result, "source_mode", "replay"),
        "session_seed": getattr(result, "session_seed").to_dict(),
        "provider_health": dict(getattr(result, "provider_health", {})),
        "provider_health_overview": dict(getattr(result, "provider_health_overview", {})),
        "decision_summary": dict(getattr(result, "decision_summary", {})),
        "event_audit_rows": list(getattr(result, "event_audit_rows", [])),
        "summary": dict(getattr(result, "summary", {})),
        "artifacts": artifacts,
    }


def build_intraday_replay_summary(
    *,
    result: object,
    profile_name: str,
    config_hash: str,
    artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "job_name": "replay-session",
        "run_id": getattr(result, "manifest").run_id,
        "trade_date": getattr(result, "manifest").trade_date,
        "profile_name": profile_name,
        "config_hash": config_hash,
        "status": getattr(result, "manifest").status.value,
        "source_mode": getattr(result, "source_mode", "replay"),
        "provider_health": dict(getattr(result, "provider_health", {})),
        "provider_health_overview": dict(getattr(result, "provider_health_overview", {})),
        "decision_summary": dict(getattr(result, "decision_summary", {})),
        "summary": dict(getattr(result, "summary", {})),
        "artifacts": artifacts,
    }
