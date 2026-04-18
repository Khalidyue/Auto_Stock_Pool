"""Filesystem helpers for artifacts and reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pratical_tools.types import ArtifactEnvelope


def now_iso() -> str:
    """Return a UTC ISO timestamp."""

    return datetime.now(timezone.utc).isoformat()


def ensure_parent(path: Path) -> None:
    """Create the parent directory when needed."""

    path.parent.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: Any) -> None:
    """Write pretty-printed JSON."""

    ensure_parent(path)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path: Path, rows: list[Any]) -> None:
    """Write JSONL rows."""

    ensure_parent(path)
    content = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text(content + ("\n" if content else ""), encoding="utf-8")


def write_markdown(path: Path, content: str) -> None:
    """Write markdown content."""

    ensure_parent(path)
    path.write_text(content, encoding="utf-8")


def envelope_to_payload(envelope: ArtifactEnvelope) -> dict[str, Any]:
    """Convert an artifact envelope into JSON-ready payload."""

    return envelope.to_dict()
