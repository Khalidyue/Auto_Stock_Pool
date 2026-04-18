from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .context import DashboardContext, discover_profiles


COMMAND_SPECS = [
    {"name": "run-daily", "label": "Run Daily", "page": "premarket"},
    {"name": "re-verify", "label": "Re-Verify", "page": "premarket"},
    {"name": "build-premarket-seed", "label": "Build Premarket Seed", "page": "premarket"},
    {"name": "run-intraday-session", "label": "Run Intraday Session", "page": "intraday"},
    {"name": "replay-session", "label": "Replay Session", "page": "replay"},
    {"name": "record-intraday-action", "label": "Record Intraday Action", "page": "operator"},
    {"name": "re-evaluate-intraday", "label": "Re-Evaluate Intraday", "page": "operator"},
    {"name": "run-backtest", "label": "Run Backtest", "page": "runs"},
]


class ArtifactService:
    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()

    def build_context_payload(self, context: DashboardContext, *, current_page: str) -> dict[str, Any]:
        return {
            "current_page": current_page,
            "context": context.as_dict(),
            "profiles": discover_profiles(self.base_dir),
            "event_sources": ["replay", "real", "profile"],
            "commands": list(COMMAND_SPECS),
            "paths": {
                "run_registry": self._relative(self.manifests_dir / "run_registry.json"),
                "latest_runs": self._relative(self.manifests_dir / "latest_runs.json"),
                "checkpoints": self._relative(self.manifests_dir / "checkpoints"),
            },
        }

    def get_premarket_payload(self, context: DashboardContext) -> dict[str, Any]:
        date_slug = self._date_slug(context.trade_date)
        seed_path = self.candidates_dir / f"session_seed_{date_slug}.json"
        manual_review_path = self.reviews_dir / f"manual_review_queue_{date_slug}.json"
        provisional_path = self.candidates_dir / f"provisional_candidates_{date_slug}.json"
        verified_path = self.candidates_dir / f"verified_candidates_{date_slug}.json"
        seed = self._read_json(seed_path) or {}
        manual_review = self._read_json(manual_review_path) or {}
        provisional = self._read_json(provisional_path) or {}
        verified = self._read_json(verified_path) or {}
        records = list(seed.get("records", [])) if isinstance(seed, dict) else []
        return {
            "available": seed_path.exists(),
            "trade_date": context.trade_date,
            "verification_session_date": context.verification_session_date,
            "seed": seed,
            "records": records,
            "manual_review": manual_review,
            "provisional": provisional,
            "verified": verified,
            "summary": {
                "watchlist_size": len(records),
                "approved_candidates": len(verified.get("items", []) if isinstance(verified, dict) else []),
                "manual_review_count": len(manual_review.get("items", []) if isinstance(manual_review, dict) else []),
            },
            "paths": {
                "session_seed": self._relative(seed_path),
                "manual_review": self._relative(manual_review_path),
                "provisional": self._relative(provisional_path),
                "verified": self._relative(verified_path),
            },
            "refresh_token": self._refresh_token(seed_path, manual_review_path, provisional_path, verified_path),
        }

    def get_intraday_payload(self, context: DashboardContext) -> dict[str, Any]:
        date_slug = self._date_slug(context.trade_date)
        frames_path = self.replay_intraday_dir / f"session_frames_{date_slug}.jsonl"
        alerts_path = self.reviews_intraday_dir / f"session_alerts_{date_slug}.json"
        recommendations_path = self.reviews_intraday_dir / f"session_recommendations_{date_slug}.json"
        provider_path = self.manifests_dir / f"intraday_provider_health_{date_slug}.json"
        operator_queue_path = self.reviews_intraday_dir / f"operator_queue_{date_slug}.json"
        decision_summary_path = self.reviews_intraday_dir / f"decision_summary_{date_slug}.json"
        frames = self._read_jsonl(frames_path)
        alerts = self._read_json(alerts_path) or {}
        recommendations = self._read_json(recommendations_path) or {}
        provider_health = self._read_json(provider_path) or {}
        operator_queue = self._read_json(operator_queue_path) or {}
        decision_summary = self._read_json(decision_summary_path) or {}
        symbol_rows = self._build_symbol_rows(frames=frames, alerts=alerts, recommendations=recommendations, provider_health=provider_health)
        provider_summary = self._summarize_provider_health(provider_health)
        return {
            "available": frames_path.exists() or alerts_path.exists(),
            "trade_date": context.trade_date,
            "source_mode": context.event_source,
            "symbol_rows": symbol_rows,
            "frames": frames,
            "alerts": alerts,
            "recommendations": recommendations,
            "provider_health": provider_health,
            "provider_summary": provider_summary,
            "operator_queue": operator_queue,
            "decision_summary": decision_summary,
            "summary": {
                "tracked_symbols": len(symbol_rows),
                "alert_count": len(alerts.get("items", []) if isinstance(alerts, dict) else []),
                "recommendation_count": len(recommendations.get("items", []) if isinstance(recommendations, dict) else []),
                "queue_size": len(operator_queue.get("items", []) if isinstance(operator_queue, dict) else []),
                "provider_state": provider_summary.get("state", "missing"),
            },
            "paths": {
                "session_frames": self._relative(frames_path),
                "session_alerts": self._relative(alerts_path),
                "session_recommendations": self._relative(recommendations_path),
                "provider_health": self._relative(provider_path),
                "operator_queue": self._relative(operator_queue_path),
                "decision_summary": self._relative(decision_summary_path),
            },
            "refresh_token": self._refresh_token(
                frames_path,
                alerts_path,
                recommendations_path,
                provider_path,
                operator_queue_path,
                decision_summary_path,
            ),
        }

    def get_alerts_payload(self, context: DashboardContext) -> dict[str, Any]:
        date_slug = self._date_slug(context.trade_date)
        alerts_path = self.reviews_intraday_dir / f"session_alerts_{date_slug}.json"
        suppressed_path = self.reviews_intraday_dir / f"suppressed_alerts_{date_slug}.json"
        recommendations_path = self.reviews_intraday_dir / f"session_recommendations_{date_slug}.json"
        decision_summary_path = self.reviews_intraday_dir / f"decision_summary_{date_slug}.json"
        alert_status_path = self.reviews_intraday_dir / f"alert_status_{date_slug}.json"
        return {
            "available": alerts_path.exists() or suppressed_path.exists(),
            "trade_date": context.trade_date,
            "alerts": self._read_json(alerts_path) or {},
            "suppressed_alerts": self._read_json(suppressed_path) or {},
            "recommendations": self._read_json(recommendations_path) or {},
            "decision_summary": self._read_json(decision_summary_path) or {},
            "alert_status": self._read_json(alert_status_path) or {},
            "paths": {
                "session_alerts": self._relative(alerts_path),
                "suppressed_alerts": self._relative(suppressed_path),
                "session_recommendations": self._relative(recommendations_path),
                "decision_summary": self._relative(decision_summary_path),
                "alert_status": self._relative(alert_status_path),
            },
            "refresh_token": self._refresh_token(
                alerts_path,
                suppressed_path,
                recommendations_path,
                decision_summary_path,
                alert_status_path,
            ),
        }

    def get_operator_payload(self, context: DashboardContext) -> dict[str, Any]:
        date_slug = self._date_slug(context.trade_date)
        operator_queue_path = self.reviews_intraday_dir / f"operator_queue_{date_slug}.json"
        alert_status_path = self.reviews_intraday_dir / f"alert_status_{date_slug}.json"
        manual_summary_path = self.reviews_intraday_dir / f"manual_input_summary_{date_slug}.json"
        manual_diff_path = self.reviews_intraday_dir / f"manual_replay_diff_{date_slug}.json"
        operator_actions_path = self.reviews_intraday_dir / f"operator_actions_{date_slug}.jsonl"
        operator_queue = self._read_json(operator_queue_path) or {}
        alert_status = self._read_json(alert_status_path) or {}
        manual_summary = self._read_json(manual_summary_path) or {}
        manual_diff = self._read_json(manual_diff_path) or {}
        operator_actions = self._read_jsonl(operator_actions_path)
        queue_items = operator_queue.get("items", []) if isinstance(operator_queue, dict) else []
        first_queue_item = queue_items[0] if queue_items else {}
        payload = {
            "available": operator_queue_path.exists() or alert_status_path.exists(),
            "trade_date": context.trade_date,
            "operator_queue": operator_queue,
            "alert_status": alert_status,
            "manual_input_summary": manual_summary,
            "manual_replay_diff": manual_diff,
            "operator_actions": operator_actions,
            "summary": {
                "queue_size": len(queue_items),
                "alert_status_count": len(alert_status.get("items", []) if isinstance(alert_status, dict) else []),
                "operator_action_count": len(operator_actions),
                "manual_event_count": manual_summary.get("summary", {}).get("manual_event_count", 0)
                if isinstance(manual_summary, dict)
                else 0,
                "manual_override_count": manual_summary.get("summary", {}).get("manual_override_count", 0)
                if isinstance(manual_summary, dict)
                else 0,
            },
            "path_hints": {
                "event_path": self._relative(self.replay_intraday_dir / f"canonical_intraday_events_{date_slug}.jsonl"),
                "action_path": self._relative(operator_actions_path),
                "manual_event_path": first_queue_item.get(
                    "manual_event_import_path",
                    self._relative(self.base_dir / "runtime" / "manual" / f"intraday_events_{date_slug}.jsonl"),
                ),
                "manual_override_path": first_queue_item.get(
                    "manual_override_path",
                    self._relative(self.base_dir / "runtime" / "manual" / f"intraday_overrides_{date_slug}.jsonl"),
                ),
            },
            "paths": {
                "operator_queue": self._relative(operator_queue_path),
                "alert_status": self._relative(alert_status_path),
                "manual_input_summary": self._relative(manual_summary_path),
                "manual_replay_diff": self._relative(manual_diff_path),
                "operator_actions": self._relative(operator_actions_path),
            },
            "refresh_token": self._refresh_token(
                operator_queue_path,
                alert_status_path,
                manual_summary_path,
                manual_diff_path,
                operator_actions_path,
            ),
        }
        return payload

    def get_replay_payload(self, context: DashboardContext, *, variant: str = "baseline") -> dict[str, Any]:
        date_slug = self._date_slug(context.trade_date)
        if variant == "baseline":
            events_path = self.replay_intraday_dir / f"canonical_intraday_events_{date_slug}.jsonl"
            frames_path = self.replay_intraday_dir / f"session_frames_{date_slug}.jsonl"
            attribution_path = self.replay_intraday_dir / f"session_attribution_{date_slug}.json"
            audit_path = self.replay_intraday_dir / f"event_audit_{date_slug}.json"
            decision_summary_path = self.replay_intraday_dir / f"decision_summary_{date_slug}.json"
            alerts_path = self.replay_intraday_dir / f"session_alerts_{date_slug}.json"
            recommendations_path = self.replay_intraday_dir / f"session_recommendations_{date_slug}.json"
        else:
            prefix = "manual_re_evaluated_"
            events_path = self.replay_intraday_dir / f"{prefix}events_{date_slug}.jsonl"
            frames_path = self.replay_intraday_dir / f"{prefix}frames_{date_slug}.jsonl"
            attribution_path = self.replay_intraday_dir / f"{prefix}attribution_{date_slug}.json"
            audit_path = self.replay_intraday_dir / f"{prefix}event_audit_{date_slug}.json"
            decision_summary_path = self.replay_intraday_dir / f"{prefix}decision_summary_{date_slug}.json"
            alerts_path = self.replay_intraday_dir / f"{prefix}alerts_{date_slug}.json"
            recommendations_path = self.replay_intraday_dir / f"{prefix}recommendations_{date_slug}.json"
        events = self._read_jsonl(events_path)
        frames = self._read_jsonl(frames_path)
        alerts = self._read_json(alerts_path) or {}
        recommendations = self._read_json(recommendations_path) or {}
        attribution = self._read_json(attribution_path) or []
        event_audit = self._read_json(audit_path) or []
        decision_summary = self._read_json(decision_summary_path) or {}
        return {
            "available": events_path.exists() or frames_path.exists(),
            "trade_date": context.trade_date,
            "variant": variant,
            "events": events[:200],
            "frames": frames[:200],
            "alerts": alerts,
            "recommendations": recommendations,
            "attribution": attribution[:200] if isinstance(attribution, list) else attribution,
            "event_audit": event_audit[:200] if isinstance(event_audit, list) else event_audit,
            "decision_summary": decision_summary,
            "summary": {
                "event_count": len(events),
                "frame_count": len(frames),
                "alert_count": len(alerts.get("items", alerts) if isinstance(alerts, dict) else alerts),
                "recommendation_count": len(recommendations.get("items", recommendations) if isinstance(recommendations, dict) else recommendations),
            },
            "paths": {
                "events": self._relative(events_path),
                "frames": self._relative(frames_path),
                "attribution": self._relative(attribution_path),
                "event_audit": self._relative(audit_path),
                "decision_summary": self._relative(decision_summary_path),
            },
            "refresh_token": self._refresh_token(
                events_path,
                frames_path,
                attribution_path,
                audit_path,
                decision_summary_path,
                alerts_path,
                recommendations_path,
            ),
        }

    def get_runs_payload(self, context: DashboardContext, *, runner_snapshot: dict[str, Any], monitor_status: dict[str, Any]) -> dict[str, Any]:
        registry_path = self.manifests_dir / "run_registry.json"
        latest_runs_path = self.manifests_dir / "latest_runs.json"
        checkpoints_dir = self.manifests_dir / "checkpoints"
        registry = self._read_json(registry_path) or []
        latest_runs = self._read_json(latest_runs_path) or {}
        checkpoints = self._read_checkpoints(checkpoints_dir)
        registry_items = sorted(
            registry if isinstance(registry, list) else [],
            key=lambda item: str(item.get("completed_at") or item.get("started_at") or ""),
            reverse=True,
        )[:25]
        return {
            "trade_date": context.trade_date,
            "registry": registry_items,
            "latest_runs": latest_runs,
            "checkpoints": checkpoints,
            "runner": runner_snapshot,
            "monitor": monitor_status,
            "commands": list(COMMAND_SPECS),
            "paths": {
                "run_registry": self._relative(registry_path),
                "latest_runs": self._relative(latest_runs_path),
                "checkpoints": self._relative(checkpoints_dir),
            },
            "refresh_token": self._refresh_token(registry_path, latest_runs_path, *[item["_path"] for item in checkpoints]),
        }

    @property
    def candidates_dir(self) -> Path:
        return self.base_dir / "runtime" / "candidates"

    @property
    def replay_intraday_dir(self) -> Path:
        return self.base_dir / "runtime" / "replay" / "intraday"

    @property
    def reviews_dir(self) -> Path:
        return self.base_dir / "runtime" / "reviews"

    @property
    def reviews_intraday_dir(self) -> Path:
        return self.reviews_dir / "intraday"

    @property
    def manifests_dir(self) -> Path:
        return self.base_dir / "runtime" / "manifests"

    def _build_symbol_rows(
        self,
        *,
        frames: list[dict[str, Any]],
        alerts: dict[str, Any],
        recommendations: dict[str, Any],
        provider_health: dict[str, Any],
    ) -> list[dict[str, Any]]:
        latest_frames: dict[str, dict[str, Any]] = {}
        for frame in frames:
            symbol = str(frame.get("symbol", ""))
            latest_frames[symbol] = frame
        latest_alerts: dict[str, dict[str, Any]] = {}
        for item in alerts.get("items", []) if isinstance(alerts, dict) else []:
            latest_alerts[str(item.get("symbol", ""))] = item
        latest_recommendations: dict[str, dict[str, Any]] = {}
        for item in recommendations.get("items", []) if isinstance(recommendations, dict) else []:
            latest_recommendations[str(item.get("symbol", ""))] = item
        symbol_states = (
            provider_health.get("intraday_events", {}).get("symbol_states", {})
            if isinstance(provider_health, dict)
            else {}
        )
        rows = []
        for symbol in sorted(latest_frames):
            frame = latest_frames[symbol]
            score_snapshot = frame.get("score_snapshot", {})
            alert_item = latest_alerts.get(symbol, {})
            recommendation_item = latest_recommendations.get(symbol, {})
            rows.append(
                {
                    "symbol": symbol,
                    "event_time": frame.get("event", {}).get("event_time", frame.get("event_time", "")),
                    "signal_state": frame.get("transition", {}).get("to_state", ""),
                    "total_score": score_snapshot.get("total_score"),
                    "score_delta": score_snapshot.get("score_delta"),
                    "static_total": score_snapshot.get("component_scores", {}).get("static_total"),
                    "dynamic_total": score_snapshot.get("component_scores", {}).get("dynamic_total"),
                    "penalty_total": score_snapshot.get("component_scores", {}).get("penalty_total"),
                    "reason_codes": score_snapshot.get("reason_codes", []),
                    "latest_alert": alert_item.get("alert_tier", ""),
                    "latest_alert_message": alert_item.get("message", ""),
                    "latest_recommendation": recommendation_item.get("recommendation_type", ""),
                    "provider_state": symbol_states.get(symbol, {}).get("state", provider_health.get("intraday_events", {}).get("state", "missing")),
                    "fallback_used": bool(symbol_states.get(symbol, {}).get("fallback_used", provider_health.get("intraday_events", {}).get("fallback_used", False))),
                }
            )
        return rows

    def _summarize_provider_health(self, payload: dict[str, Any]) -> dict[str, Any]:
        intraday = payload.get("intraday_events", {}) if isinstance(payload, dict) else {}
        return {
            "state": intraday.get("state", "missing"),
            "selected_provider_name": intraday.get("selected_provider_name", ""),
            "fallback_used": bool(intraday.get("fallback_used", False)),
            "manual_review_required": bool(intraday.get("manual_review_required", False)),
            "fail_closed": bool(intraday.get("fail_closed", False)),
            "reason_codes": intraday.get("reason_codes", []),
        }

    def _read_checkpoints(self, checkpoints_dir: Path, *, limit: int = 20) -> list[dict[str, Any]]:
        if not checkpoints_dir.exists():
            return []
        files = sorted(checkpoints_dir.glob("*.json"), key=lambda path: path.stat().st_mtime_ns, reverse=True)[:limit]
        rows = []
        for path in files:
            payload = self._read_json(path) or {}
            if isinstance(payload, dict):
                payload = dict(payload)
                payload["_path"] = self._relative(path)
                rows.append(payload)
        return rows

    def _read_json(self, path: Path) -> Any:
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _read_jsonl(self, path: Path) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows

    def _refresh_token(self, *paths: Path) -> str:
        digest = hashlib.sha256()
        for path in paths:
            path_obj = Path(path)
            if path_obj.exists():
                stat = path_obj.stat()
                digest.update(str(path_obj).encode("utf-8"))
                digest.update(str(stat.st_mtime_ns).encode("utf-8"))
                digest.update(str(stat.st_size).encode("utf-8"))
            else:
                digest.update(f"missing:{path_obj}".encode("utf-8"))
        return digest.hexdigest()[:16]

    def _date_slug(self, trade_date: str) -> str:
        return trade_date.replace("-", "")

    def _relative(self, path: Path) -> str:
        return str(path.resolve()).replace("\\", "/")
