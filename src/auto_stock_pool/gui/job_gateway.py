from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from ..app.jobs import (
    build_premarket_seed_job,
    record_intraday_action_job,
    re_evaluate_intraday_job,
    replay_session_job,
    reverify_manual_review_job,
    run_backtest_job,
    run_daily_job,
    run_intraday_session_job,
)


class JobGateway:
    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()

    def resolve(self, job_name: str) -> Callable[..., dict[str, Any]]:
        lookup: dict[str, Callable[..., dict[str, Any]]] = {
            "run-daily": self.run_daily,
            "run-backtest": self.run_backtest,
            "re-verify": self.re_verify,
            "build-premarket-seed": self.build_premarket_seed,
            "run-intraday-session": self.run_intraday_session,
            "replay-session": self.replay_session,
            "record-intraday-action": self.record_intraday_action,
            "re-evaluate-intraday": self.re_evaluate_intraday,
        }
        if job_name not in lookup:
            raise KeyError(f"Unsupported dashboard job: {job_name}")
        return lookup[job_name]

    def run_daily(self, **kwargs: Any) -> dict[str, Any]:
        result = run_daily_job(base_dir=kwargs["base_dir"], profile=kwargs["profile"], trade_date=kwargs["trade_date"], verification_session_date=kwargs.get("verification_session_date"))
        return {
            "job_name": "run-daily",
            "run_id": result.manifest.run_id,
            "status": result.manifest.status.value,
            "trade_date": result.manifest.trade_date,
            "verification_session_date": result.manifest.verification_session_date,
            "counts": dict(result.manifest.counts),
        }

    def run_backtest(self, **kwargs: Any) -> dict[str, Any]:
        report = run_backtest_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            start_date=kwargs["start_date"],
            end_date=kwargs["end_date"],
        )
        return {
            "job_name": "run-backtest",
            "run_id": f"backtest:{kwargs['start_date']}:{kwargs['end_date']}",
            "status": "succeeded",
            "summary": dict(getattr(report, "summary", {})),
            "days": len(getattr(report, "days", [])),
        }

    def re_verify(self, **kwargs: Any) -> dict[str, Any]:
        result = reverify_manual_review_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs["verification_session_date"],
        )
        return {
            "job_name": "re-verify",
            "run_id": result.manifest.run_id,
            "status": result.manifest.status.value,
            "trade_date": result.manifest.trade_date,
            "verification_session_date": result.manifest.verification_session_date,
            "counts": dict(result.manifest.counts),
        }

    def build_premarket_seed(self, **kwargs: Any) -> dict[str, Any]:
        result = build_premarket_seed_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs.get("verification_session_date"),
        )
        return {
            "job_name": "build-premarket-seed",
            "run_id": result.session_seed.run_id,
            "status": result.daily_result.manifest.status.value,
            "trade_date": result.session_seed.trade_date,
            "watchlist_size": len(result.session_seed.records),
            "excluded_symbols": len(result.session_seed.excluded_symbols),
        }

    def run_intraday_session(self, **kwargs: Any) -> dict[str, Any]:
        result = run_intraday_session_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs.get("verification_session_date"),
            event_path=kwargs.get("event_path"),
            event_source=kwargs.get("event_source"),
        )
        return self._intraday_result_payload("run-intraday-session", result)

    def replay_session(self, **kwargs: Any) -> dict[str, Any]:
        result = replay_session_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs.get("verification_session_date"),
            event_path=kwargs.get("event_path"),
            event_source=kwargs.get("event_source"),
        )
        return self._intraday_result_payload("replay-session", result)

    def record_intraday_action(self, **kwargs: Any) -> dict[str, Any]:
        action = record_intraday_action_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs.get("verification_session_date"),
            operator_id=kwargs["operator_id"],
            action_type=kwargs["action_type"],
            symbol=kwargs["symbol"],
            event_time=kwargs["event_time"],
            alert_tier=kwargs["alert_tier"],
            reason_codes=list(kwargs["reason_codes"]),
            source_refs=list(kwargs["source_refs"]),
            note=kwargs.get("note", ""),
        )
        return {
            "job_name": "record-intraday-action",
            "run_id": action["action_id"],
            "status": "succeeded",
            "trade_date": action["trade_date"],
            "symbol": action["symbol"],
            "action_type": action["action_type"],
        }

    def record_and_re_evaluate(self, **kwargs: Any) -> dict[str, Any]:
        action_payload = self.record_intraday_action(**kwargs)
        re_payload = self.re_evaluate_intraday(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs.get("verification_session_date"),
            event_path=kwargs.get("event_path"),
            action_path=kwargs.get("action_path"),
            manual_event_path=kwargs.get("manual_event_path"),
            manual_override_path=kwargs.get("manual_override_path"),
        )
        return {
            "job_name": "record-intraday-action",
            "run_id": action_payload["run_id"],
            "status": re_payload["status"],
            "action": action_payload,
            "re_evaluate": re_payload,
        }

    def re_evaluate_intraday(self, **kwargs: Any) -> dict[str, Any]:
        result = re_evaluate_intraday_job(
            base_dir=kwargs["base_dir"],
            profile=kwargs["profile"],
            trade_date=kwargs["trade_date"],
            verification_session_date=kwargs.get("verification_session_date"),
            event_path=kwargs.get("event_path"),
            action_path=kwargs.get("action_path"),
            manual_event_path=kwargs.get("manual_event_path"),
            manual_override_path=kwargs.get("manual_override_path"),
        )
        return self._intraday_result_payload("re-evaluate-intraday", result)

    def _intraday_result_payload(self, job_name: str, result: Any) -> dict[str, Any]:
        return {
            "job_name": job_name,
            "run_id": result.manifest.run_id,
            "status": result.manifest.status.value,
            "trade_date": result.manifest.trade_date,
            "source_mode": getattr(result, "source_mode", ""),
            "events_processed": result.summary.get("events_processed", 0),
            "alerts": len(getattr(result, "alerts", [])),
            "suppressed_alerts": len(getattr(result, "suppressed_alerts", [])),
            "recommendations": len(getattr(result, "recommendations", [])),
            "result_fingerprint": result.summary.get("result_fingerprint", ""),
        }
