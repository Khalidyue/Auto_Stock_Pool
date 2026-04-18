from __future__ import annotations

import hashlib
import json
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.storage.locking import atomic_write_bytes, file_lock


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(value: str) -> str:
    return value.replace(":", "_").replace("/", "_").replace("\\", "_").replace(" ", "_")


@dataclass(slots=True)
class RunTicket:
    ticket_id: str
    job_name: str
    logical_run_key: str
    profile_name: str
    config_hash: str
    started_at: str
    metadata: dict[str, Any] = field(default_factory=dict)


class RuntimeRegistry:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.base_dir = config.base_dir

    def start_run(self, job_name: str, logical_run_key: str, **metadata: Any) -> RunTicket:
        ticket = RunTicket(
            ticket_id=f"{job_name}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}",
            job_name=job_name,
            logical_run_key=logical_run_key,
            profile_name=self.config.profile_name,
            config_hash=self.config.config_hash,
            started_at=_utc_now(),
            metadata=metadata,
        )
        with file_lock(self._run_registry_path()):
            registry = self._read_json(self._run_registry_path())
            attempts = registry if isinstance(registry, list) else []
            attempts.append(
                {
                    "ticket_id": ticket.ticket_id,
                    "job_name": job_name,
                    "logical_run_key": logical_run_key,
                    "profile_name": self.config.profile_name,
                    "config_hash": self.config.config_hash,
                    "status": "running",
                    "started_at": ticket.started_at,
                    "completed_at": None,
                    "run_id": None,
                    "metadata": metadata,
                }
            )
            self._write_json(self._run_registry_path(), attempts, use_lock=False)
        self._write_json(
            self._checkpoint_path(logical_run_key),
            {
                "ticket_id": ticket.ticket_id,
                "status": "running",
                "job_name": job_name,
                "logical_run_key": logical_run_key,
                "started_at": ticket.started_at,
                "metadata": metadata,
            },
        )
        return ticket

    def complete_run(
        self,
        ticket: RunTicket,
        *,
        status: str,
        run_id: str,
        summary: dict[str, Any],
        artifacts: list[dict[str, Any]],
    ) -> None:
        finished_at = _utc_now()
        with file_lock(self._run_registry_path()):
            registry = self._read_json(self._run_registry_path())
            attempts = registry if isinstance(registry, list) else []
            for attempt in attempts:
                if attempt.get("ticket_id") != ticket.ticket_id:
                    continue
                attempt["status"] = status
                attempt["completed_at"] = finished_at
                attempt["run_id"] = run_id
                attempt["artifact_count"] = len(artifacts)
                attempt["summary_path"] = summary.get("summary_path")
                break
            self._write_json(self._run_registry_path(), attempts, use_lock=False)
        self._write_json(
            self._checkpoint_path(ticket.logical_run_key),
            {
                "ticket_id": ticket.ticket_id,
                "status": status,
                "job_name": ticket.job_name,
                "logical_run_key": ticket.logical_run_key,
                "run_id": run_id,
                "completed_at": finished_at,
                "artifact_count": len(artifacts),
                "summary_path": summary.get("summary_path"),
            },
        )
        if self.config.runtime.rerun.keep_latest_success_pointer and status in {"succeeded", "degraded"}:
            with file_lock(self._latest_runs_path()):
                latest_runs = self._read_json(self._latest_runs_path())
                latest_runs = latest_runs if isinstance(latest_runs, dict) else {}
                latest_runs[ticket.logical_run_key] = {
                    "ticket_id": ticket.ticket_id,
                    "run_id": run_id,
                    "status": status,
                    "completed_at": finished_at,
                    "summary_path": summary.get("summary_path"),
                }
                self._write_json(self._latest_runs_path(), latest_runs, use_lock=False)

    def fail_run(self, ticket: RunTicket, error: Exception, artifacts: list[dict[str, Any]]) -> None:
        finished_at = _utc_now()
        trace_path = self._error_trace_dir() / f"{ticket.ticket_id}.log"
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        trace_path.write_text(traceback.format_exc(), encoding="utf-8")
        with file_lock(self._run_registry_path()):
            registry = self._read_json(self._run_registry_path())
            attempts = registry if isinstance(registry, list) else []
            for attempt in attempts:
                if attempt.get("ticket_id") != ticket.ticket_id:
                    continue
                attempt["status"] = "failed"
                attempt["completed_at"] = finished_at
                attempt["error_type"] = type(error).__name__
                attempt["error_message"] = str(error)
                attempt["error_trace_path"] = self._relative(trace_path)
                attempt["artifact_count"] = len(artifacts)
                break
            self._write_json(self._run_registry_path(), attempts, use_lock=False)
        self._write_json(
            self._checkpoint_path(ticket.logical_run_key),
            {
                "ticket_id": ticket.ticket_id,
                "status": "failed",
                "job_name": ticket.job_name,
                "logical_run_key": ticket.logical_run_key,
                "completed_at": finished_at,
                "error_type": type(error).__name__,
                "error_message": str(error),
                "error_trace_path": self._relative(trace_path),
                "artifact_count": len(artifacts),
            },
        )

    def write_summary(self, logical_name: str, payload: dict[str, Any]) -> Path:
        summary_dir = self.base_dir / self.config.runtime.rerun.summary_dir
        summary_dir.mkdir(parents=True, exist_ok=True)
        summary_path = summary_dir / f"{_slug(logical_name)}.json"
        self._write_json(summary_path, payload)
        return summary_path

    def _run_registry_path(self) -> Path:
        return self.base_dir / self.config.runtime.rerun.run_registry_path

    def _latest_runs_path(self) -> Path:
        return self.base_dir / self.config.runtime.rerun.latest_runs_path

    def _checkpoint_dir(self) -> Path:
        path = self.base_dir / self.config.runtime.rerun.checkpoint_dir
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _checkpoint_path(self, logical_run_key: str) -> Path:
        slug = _slug(logical_run_key)
        digest = hashlib.sha256(logical_run_key.encode("utf-8")).hexdigest()[:16]
        prefix = slug[:48].rstrip("_") or "checkpoint"
        return self._checkpoint_dir() / f"{prefix}_{digest}.json"

    def _error_trace_dir(self) -> Path:
        path = self.base_dir / self.config.runtime.rerun.error_trace_dir
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _read_json(self, path: Path) -> Any:
        if not path.exists():
            return {} if path.name == self._latest_runs_path().name else []
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _write_json(self, path: Path, payload: Any, *, use_lock: bool = True) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        atomic_write_bytes(path, data, use_lock=use_lock)

    def _relative(self, path: Path) -> str:
        return str(path.resolve().relative_to(self.base_dir.resolve())).replace("\\", "/")
