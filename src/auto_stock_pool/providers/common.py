from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from auto_stock_pool.providers.models import ProviderFetchError


def read_local_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    if path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            return [payload]
        raise ProviderFetchError(f"Unsupported JSON payload type: {type(payload)!r}")
    if path.suffix.lower() == ".jsonl":
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                if not isinstance(payload, dict):
                    raise ProviderFetchError(f"Unsupported JSONL payload type: {type(payload)!r}")
                rows.append(payload)
        return rows
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ProviderFetchError(f"Unsupported local source format: {path}")
