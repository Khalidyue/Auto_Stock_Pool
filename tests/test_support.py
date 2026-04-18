from __future__ import annotations

import csv
import json
import shutil
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURE_SOURCE = ROOT / "tests" / "fixtures" / "source"
FIXTURE_INTRADAY = ROOT / "tests" / "fixtures" / "intraday"
RUNTIME_SUBDIRS = [
    "runtime/raw",
    "runtime/normalized",
    "runtime/features",
    "runtime/replay",
    "runtime/candidates",
    "runtime/backtests",
    "runtime/dry_run",
    "runtime/reviews",
    "runtime/logs",
    "runtime/manifests",
]

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@contextmanager
def temporary_workspace() -> Iterator[Path]:
    scratch_root = ROOT / "tests" / ".tmp_workspaces"
    scratch_root.mkdir(parents=True, exist_ok=True)
    workspace = scratch_root / f"workspace_{uuid.uuid4().hex}"
    try:
        shutil.copytree(ROOT / "configs", workspace / "configs")
        shutil.copytree(FIXTURE_SOURCE, workspace / "tests" / "fixtures" / "source")
        if FIXTURE_INTRADAY.exists():
            shutil.copytree(FIXTURE_INTRADAY, workspace / "tests" / "fixtures" / "intraday")
        for relative_path in RUNTIME_SUBDIRS:
            (workspace / relative_path).mkdir(parents=True, exist_ok=True)
        yield workspace
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_jsonl(path: Path) -> list[object]:
    rows: list[object] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text(payload + ("\n" if payload else ""), encoding="utf-8")


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: Path, rows: list[dict[str, object]], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = fieldnames or list(rows[0].keys()) if rows else fieldnames
    if not names:
        raise ValueError("fieldnames are required when writing an empty CSV fixture")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)
