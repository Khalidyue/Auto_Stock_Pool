from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.models import IntradaySessionResult
from auto_stock_pool.interfaces.storage import ArtifactStore


class SessionReplayStore:
    def __init__(self, config: AppConfig, store: ArtifactStore) -> None:
        self.config = config
        self.store = store

    def persist(self, result: IntradaySessionResult) -> dict[str, str]:
        date_slug = result.manifest.trade_date.replace("-", "")
        replay_dir = self.config.path(self.config.system.paths.replay_dir) / "intraday"
        logs_dir = self.config.path(self.config.system.paths.logs_dir)
        manifests_dir = self.config.path(self.config.system.paths.manifests_dir)
        canonical_events_path = replay_dir / f"canonical_intraday_events_{date_slug}.jsonl"
        event_audit_path = replay_dir / f"event_audit_{date_slug}.json"
        frames_path = replay_dir / f"session_frames_{date_slug}.jsonl"
        alerts_path = replay_dir / f"session_alerts_{date_slug}.json"
        suppressed_alerts_path = replay_dir / f"suppressed_alerts_{date_slug}.json"
        advice_path = replay_dir / f"session_recommendations_{date_slug}.json"
        attribution_path = replay_dir / f"session_attribution_{date_slug}.json"
        decision_summary_path = replay_dir / f"decision_summary_{date_slug}.json"
        manifest_path = manifests_dir / f"intraday_session_manifest_{date_slug}.json"
        log_path = logs_dir / f"intraday_session_{date_slug}.jsonl"

        self.store.write_jsonl(canonical_events_path, [event.to_dict() for event in result.canonical_events])
        self.store.write_json(event_audit_path, list(result.event_audit_rows))
        self.store.write_jsonl(frames_path, [frame.to_dict() for frame in result.frames])
        self.store.write_json(alerts_path, [alert.to_dict() for alert in result.alerts])
        self.store.write_json(suppressed_alerts_path, [alert.to_dict() for alert in result.suppressed_alerts])
        self.store.write_json(advice_path, [item.to_dict() for item in result.recommendations])
        self.store.write_json(attribution_path, [item.to_dict() for item in result.attributions])
        self.store.write_json(decision_summary_path, dict(result.decision_summary))
        self.store.write_json(manifest_path, result.manifest)
        self.store.write_jsonl(log_path, [self._frame_log_row(frame) for frame in result.frames])
        return {
            "canonical_events": self._normalized(canonical_events_path),
            "event_audit": self._normalized(event_audit_path),
            "frames": self._normalized(frames_path),
            "alerts": self._normalized(alerts_path),
            "suppressed_alerts": self._normalized(suppressed_alerts_path),
            "recommendations": self._normalized(advice_path),
            "attribution": self._normalized(attribution_path),
            "decision_summary": self._normalized(decision_summary_path),
            "manifest": self._normalized(manifest_path),
            "log": self._normalized(log_path),
        }

    def load_session(self, trade_date: str) -> list[dict[str, Any]]:
        date_slug = trade_date.replace("-", "")
        frames_path = self.config.path(self.config.system.paths.replay_dir) / "intraday" / f"session_frames_{date_slug}.jsonl"
        if not frames_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with frames_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows

    def load_canonical_events(self, trade_date: str) -> list[dict[str, Any]]:
        date_slug = trade_date.replace("-", "")
        events_path = self.config.path(self.config.system.paths.replay_dir) / "intraday" / f"canonical_intraday_events_{date_slug}.jsonl"
        if not events_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with events_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows

    def _frame_log_row(self, frame: object) -> dict[str, Any]:
        payload = frame.to_dict()
        return {
            "symbol": payload["symbol"],
            "event_time": payload["event"]["event_time"],
            "state": payload["transition"]["to_state"],
            "total_score": payload["score_snapshot"]["total_score"],
            "alert_tier": payload["alert_decision"]["alert_tier"],
            "alert_type": payload["alert_decision"]["alert_type"],
            "alert_emitted": payload["alert_decision"]["should_emit"],
            "recommendation_type": (
                payload["recommendation"]["recommendation_type"]
                if payload.get("recommendation")
                else ""
            ),
            "recommendation_published": (
                payload["recommendation"]["should_publish"]
                if payload.get("recommendation")
                else False
            ),
        }

    def _normalized(self, path: Path) -> str:
        return str(path.resolve()).replace("\\", "/")
