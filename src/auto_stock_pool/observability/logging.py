from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from auto_stock_pool.interfaces.storage import FileArtifactStore


class AuditLogger:
    def __init__(self, store: FileArtifactStore, path: Path) -> None:
        self.store = store
        self.path = path
        self._rows: list[dict[str, Any]] = []

    def emit(self, event_type: str, level: str = "INFO", **payload: Any) -> None:
        self._rows.append(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "event_type": event_type,
                "level": level,
                **payload,
            }
        )

    def flush(self) -> None:
        self.store.write_jsonl(self.path, self._rows)
