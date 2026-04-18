"""Shared test helpers for pratical_tools."""

from __future__ import annotations

import json
import shutil
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@contextmanager
def temporary_workspace() -> Iterator[Path]:
    """Create a temporary workspace with config and fixture inputs."""

    scratch_root = ROOT / "pratical_tools" / "tests" / ".tmp_workspaces"
    scratch_root.mkdir(parents=True, exist_ok=True)
    workspace = scratch_root / f"workspace_{uuid.uuid4().hex}"
    try:
        shutil.copytree(ROOT / "pratical_tools" / "config", workspace / "pratical_tools" / "config")
        shutil.copytree(ROOT / "tests" / "fixtures", workspace / "tests" / "fixtures")
        for relative in [
            "pratical_tools/data/raw",
            "pratical_tools/data/processed",
            "pratical_tools/data/cache",
            "pratical_tools/data/artifacts",
        ]:
            (workspace / relative).mkdir(parents=True, exist_ok=True)
        yield workspace
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def read_json(path: Path) -> object:
    """Load JSON from disk."""

    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[object]:
    """Load JSONL from disk."""

    rows: list[object] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows
