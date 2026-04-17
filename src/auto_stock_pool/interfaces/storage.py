from __future__ import annotations

import csv
import json
from dataclasses import is_dataclass
from pathlib import Path
from typing import Any, Iterable, Protocol

from auto_stock_pool.domain.models import serialize_value


class ArtifactStore(Protocol):
    def write_json(self, path: Path, payload: Any) -> None: ...

    def write_jsonl(self, path: Path, rows: Iterable[dict[str, Any]]) -> None: ...

    def write_csv(self, path: Path, rows: Iterable[dict[str, Any]]) -> None: ...

    def write_markdown(self, path: Path, content: str) -> None: ...


class FileArtifactStore:
    def _ensure_parent(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)

    def write_json(self, path: Path, payload: Any) -> None:
        self._ensure_parent(path)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(self._serialize(payload), handle, ensure_ascii=False, indent=2)

    def write_jsonl(self, path: Path, rows: Iterable[dict[str, Any]]) -> None:
        self._ensure_parent(path)
        with path.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(self._serialize(row), ensure_ascii=False))
                handle.write("\n")

    def write_csv(self, path: Path, rows: Iterable[dict[str, Any]]) -> None:
        rows = list(rows)
        self._ensure_parent(path)
        if not rows:
            with path.open("w", encoding="utf-8", newline="") as handle:
                handle.write("")
            return
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    def write_markdown(self, path: Path, content: str) -> None:
        self._ensure_parent(path)
        path.write_text(content, encoding="utf-8")

    def _serialize(self, payload: Any) -> Any:
        if is_dataclass(payload):
            return serialize_value(payload)
        if isinstance(payload, list):
            return [self._serialize(item) for item in payload]
        if isinstance(payload, dict):
            return {key: self._serialize(value) for key, value in payload.items()}
        return payload
