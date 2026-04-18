"""Intraday watchlist monitoring service."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from pratical_tools.configuration import AppConfig, DataMode
from pratical_tools.io_utils import envelope_to_payload, now_iso, write_json, write_jsonl
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.models.signals import build_alerts
from pratical_tools.types import AlertEvent, ArtifactEnvelope, IntradaySnapshot


@dataclass(slots=True)
class IntradayRunResult:
    trade_date: str
    data_mode: str
    snapshots: list[IntradaySnapshot]
    alerts: list[AlertEvent]
    artifact_paths: dict[str, str]


class IntradayService:
    """Monitor only a user-defined watchlist."""

    def __init__(
        self,
        config: AppConfig,
        data_mode: DataMode,
        gateway: MarketDataGateway | None = None,
    ) -> None:
        self.config = config
        self.data_mode = data_mode
        self.gateway = gateway or MarketDataGateway(config, data_mode)
        self._previous_snapshots: dict[str, IntradaySnapshot] = {}

    def monitor_once(
        self,
        *,
        symbols: list[str],
        trade_date: str,
        iteration: int | None = None,
        artifact_namespace: str = "intraday",
    ) -> IntradayRunResult:
        """Run a single watchlist monitoring cycle."""

        bars = self.gateway.load_watchlist_intraday(symbols, trade_date=trade_date, iteration=iteration)
        snapshots = self.gateway.build_intraday_snapshots(bars)
        alerts = build_alerts(snapshots, self._previous_snapshots, self.config.intraday)
        self._previous_snapshots = {snapshot.symbol: snapshot for snapshot in snapshots}
        artifact_paths = self._write_artifacts(
            trade_date=trade_date,
            snapshots=snapshots,
            alerts=alerts,
            artifact_namespace=artifact_namespace,
        )
        return IntradayRunResult(
            trade_date=trade_date,
            data_mode=self.data_mode.value,
            snapshots=snapshots,
            alerts=alerts,
            artifact_paths=artifact_paths,
        )

    def run_smoke(
        self,
        *,
        symbols: list[str],
        trade_date: str,
        iterations: int,
        interval_seconds: int,
        artifact_namespace: str = "smoke/intraday",
    ) -> IntradayRunResult:
        """Run a short multi-iteration smoke test."""

        final_result: IntradayRunResult | None = None
        for index in range(iterations):
            final_result = self.monitor_once(
                symbols=symbols,
                trade_date=trade_date,
                iteration=index if self.data_mode in {DataMode.FIXTURE, DataMode.REAL_TUSHARE} else None,
                artifact_namespace=artifact_namespace,
            )
            if index < iterations - 1 and interval_seconds > 0:
                time.sleep(interval_seconds)
        if final_result is None:
            raise RuntimeError("Intraday smoke test ran zero iterations.")
        return final_result

    def _write_artifacts(
        self,
        *,
        trade_date: str,
        snapshots: list[IntradaySnapshot],
        alerts: list[AlertEvent],
        artifact_namespace: str,
    ) -> dict[str, str]:
        artifact_dir = self.config.resolve(self.config.paths["artifacts_dir"]) / artifact_namespace
        slug = trade_date.replace("-", "")
        mode = self.data_mode.value
        snapshots_path = artifact_dir / f"intraday_snapshots_{slug}_{mode}.jsonl"
        alerts_path = artifact_dir / f"intraday_alerts_{slug}_{mode}.jsonl"
        summary_path = artifact_dir / f"intraday_summary_{slug}_{mode}.json"

        write_jsonl(
            snapshots_path,
            [snapshot.to_dict() for snapshot in snapshots],
        )
        write_jsonl(
            alerts_path,
            [alert.to_dict() for alert in alerts],
        )
        summary_envelope = ArtifactEnvelope(
            config_hash=self.config.config_hash,
            config_version=self.config.config_version,
            generated_at=now_iso(),
            data_mode=self.data_mode.value,
            payload={
                "trade_date": trade_date,
                "snapshot_count": len(snapshots),
                "alert_count": len(alerts),
                "symbols": [snapshot.symbol for snapshot in snapshots],
            },
        )
        write_json(summary_path, envelope_to_payload(summary_envelope))
        return {
            "snapshots_jsonl": str(snapshots_path.resolve()),
            "alerts_jsonl": str(alerts_path.resolve()),
            "summary_json": str(summary_path.resolve()),
        }


def resolve_trade_date(value: str | None) -> str:
    """Resolve a trade date, defaulting to today's Asia/UTC date."""

    if value:
        return value
    return datetime.now(timezone.utc).date().isoformat()
