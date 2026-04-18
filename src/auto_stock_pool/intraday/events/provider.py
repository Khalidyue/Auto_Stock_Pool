from __future__ import annotations

import json
from pathlib import Path

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.models import EventEnvelope
from auto_stock_pool.intraday.events.normalizer import IntradayEventNormalizer


class LocalIntradayEventProvider:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.normalizer = IntradayEventNormalizer(config)

    def stream_session(
        self,
        trade_date: str,
        symbols: list[str],
        event_path: str | None = None,
        reference_prices: dict[str, float | None] | None = None,
    ) -> list[EventEnvelope]:
        path = self._resolve_path(trade_date, event_path)
        rows = self.read_rows(trade_date, event_path)
        events, _ = self.normalizer.to_events(
            rows,
            trade_date=trade_date,
            symbols=symbols,
            provider_name=f"local_file:{path.name}",
            reference_prices=reference_prices or {},
        )
        return events

    def read_rows(self, trade_date: str, event_path: str | None = None) -> list[dict]:
        path = self._resolve_path(trade_date, event_path)
        return self._read_rows(path)

    def _resolve_path(self, trade_date: str, event_path: str | None) -> Path:
        if event_path:
            candidate = Path(event_path)
            return candidate if candidate.is_absolute() else self.config.base_dir / candidate
        template = self.config.intraday.session.event_path_template
        rendered = template.format(trade_date=trade_date.replace("-", ""))
        return self.config.base_dir / rendered

    def _read_rows(self, path: Path) -> list[dict]:
        if not path.exists():
            raise FileNotFoundError(f"Intraday event fixture not found: {path}")
        if path.suffix.lower() == ".json":
            return list(json.loads(path.read_text(encoding="utf-8")))
        rows: list[dict] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows
