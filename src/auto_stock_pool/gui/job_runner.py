from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Callable


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobRunner:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dashboard-job")
        self._lock = Lock()
        self._active_job_id: str | None = None
        self._jobs: dict[str, dict[str, Any]] = {}
        self._history: list[str] = []

    def submit(
        self,
        *,
        job_name: str,
        func: Callable[..., dict[str, Any]],
        kwargs: dict[str, Any],
        source: str = "manual",
        on_busy: str = "busy",
    ) -> dict[str, Any]:
        with self._lock:
            active = self.current_job()
            if active is not None:
                status = "skipped" if on_busy == "skip" else "busy"
                return {
                    "accepted": False,
                    "status": status,
                    "job_name": job_name,
                    "active_job": active,
                }
            job_id = f"{job_name}:{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
            record = {
                "job_id": job_id,
                "job_name": job_name,
                "source": source,
                "status": "queued",
                "submitted_at": _utc_now(),
                "started_at": None,
                "finished_at": None,
                "result": None,
                "error": None,
                "context": dict(kwargs),
            }
            self._jobs[job_id] = record
            self._history.insert(0, job_id)
            self._history = self._history[:25]
            self._active_job_id = job_id
            self._executor.submit(self._run, job_id, func, kwargs)
            return {
                "accepted": True,
                "status": "accepted",
                "job_id": job_id,
                "job_name": job_name,
            }

    def current_job(self) -> dict[str, Any] | None:
        if self._active_job_id is None:
            return None
        return self._clone(self._jobs.get(self._active_job_id))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            current = self._clone(self._jobs.get(self._active_job_id))
            recent = [self._clone(self._jobs.get(job_id)) for job_id in self._history if self._jobs.get(job_id)]
        return {
            "active": current is not None,
            "current": current,
            "recent": recent,
        }

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _run(self, job_id: str, func: Callable[..., dict[str, Any]], kwargs: dict[str, Any]) -> None:
        with self._lock:
            record = self._jobs[job_id]
            record["status"] = "running"
            record["started_at"] = _utc_now()
        try:
            result = func(**kwargs)
        except Exception as exc:
            with self._lock:
                record = self._jobs[job_id]
                record["status"] = "failed"
                record["finished_at"] = _utc_now()
                record["error"] = {"type": type(exc).__name__, "message": str(exc)}
                if self._active_job_id == job_id:
                    self._active_job_id = None
            return
        with self._lock:
            record = self._jobs[job_id]
            record["status"] = "succeeded"
            record["finished_at"] = _utc_now()
            record["result"] = result
            if self._active_job_id == job_id:
                self._active_job_id = None

    def _clone(self, payload: dict[str, Any] | None) -> dict[str, Any] | None:
        return dict(payload) if isinstance(payload, dict) else None
