from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class StoreContext:
    job_name: str
    logical_run_key: str
    run_id: str = ""
    profile_name: str = ""
    config_hash: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ArtifactRecord:
    relative_path: str
    format: str
    bytes_written: int
    sha256: str
    row_count: int | None = None
    backend_targets: list[str] = field(default_factory=list)
    parquet_path: str | None = None
    write_mode: str = "created"
    created_at: str = field(default_factory=utc_now_iso)
    job_name: str = ""
    logical_run_key: str = ""
    run_id: str = ""
    profile_name: str = ""
    config_hash: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "format": self.format,
            "bytes_written": self.bytes_written,
            "sha256": self.sha256,
            "row_count": self.row_count,
            "backend_targets": list(self.backend_targets),
            "parquet_path": self.parquet_path,
            "write_mode": self.write_mode,
            "created_at": self.created_at,
            "job_name": self.job_name,
            "logical_run_key": self.logical_run_key,
            "run_id": self.run_id,
            "profile_name": self.profile_name,
            "config_hash": self.config_hash,
            "metadata": dict(self.metadata),
        }


def relative_to(base_dir: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(base_dir.resolve())).replace("\\", "/")
    except ValueError:
        return str(path.resolve()).replace("\\", "/")
