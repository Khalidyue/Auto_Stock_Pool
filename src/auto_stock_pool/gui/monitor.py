from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import Event, Lock, Thread
from typing import Any

from .context import DashboardContext
from .job_gateway import JobGateway
from .job_runner import JobRunner


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MonitorManager:
    def __init__(self, *, runner: JobRunner, gateway: JobGateway) -> None:
        self.runner = runner
        self.gateway = gateway
        self._lock = Lock()
        self._active_context: dict[str, Any] | None = None
        self._thread: Thread | None = None
        self._stop_event = Event()
        self._backend = "thread-fallback"
        self._scheduler = None
        self._job_id = "dashboard-monitor"
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
        except ImportError:
            BackgroundScheduler = None
        if BackgroundScheduler is not None:
            self._scheduler = BackgroundScheduler(daemon=True)
            self._scheduler.start()
            self._backend = "apscheduler"

    def start(
        self,
        *,
        context: DashboardContext,
        interval_seconds: int,
        event_source: str,
        event_path: str | None = None,
    ) -> dict[str, Any]:
        if interval_seconds not in {15, 30, 60}:
            raise ValueError("Monitor interval must be one of 15, 30, or 60 seconds.")
        if event_source not in {"replay", "real"}:
            raise ValueError("Monitor event_source must be replay or real.")
        if event_source == "real" and context.profile != "intraday_real_canary":
            raise ValueError("Real monitor mode is only allowed with profile intraday_real_canary.")
        self.stop()
        with self._lock:
            started_at = _utc_now()
            next_run_at = self._next_run(interval_seconds)
            self._active_context = {
                "active": True,
                "status": "running",
                "profile": context.profile,
                "trade_date": context.trade_date,
                "verification_session_date": context.verification_session_date or "",
                "event_source": event_source,
                "event_path": event_path or "",
                "interval_seconds": interval_seconds,
                "started_at": started_at,
                "last_triggered_at": "",
                "last_submit_status": "idle",
                "last_job_id": "",
                "last_error": "",
                "next_run_at": next_run_at,
                "scheduler_backend": self._backend,
            }
            self._stop_event = Event()
            if self._scheduler is not None:
                self._scheduler.add_job(
                    self._tick,
                    "interval",
                    seconds=interval_seconds,
                    id=self._job_id,
                    replace_existing=True,
                    max_instances=1,
                    coalesce=True,
                    kwargs={
                        "context": context,
                        "event_source": event_source,
                        "event_path": event_path,
                        "interval_seconds": interval_seconds,
                    },
                )
            else:
                self._thread = Thread(
                    target=self._loop,
                    kwargs={
                        "context": context,
                        "event_source": event_source,
                        "event_path": event_path,
                        "interval_seconds": interval_seconds,
                    },
                    daemon=True,
                    name="dashboard-monitor",
                )
                self._thread.start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        if self._scheduler is not None:
            try:
                self._scheduler.remove_job(self._job_id)
            except Exception:
                pass
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.1)
        self._thread = None
        if self._active_context is not None:
            self._active_context["active"] = False
            self._active_context["status"] = "stopped"
        return self.status()

    def status(self) -> dict[str, Any]:
        with self._lock:
            if self._active_context is None:
                return {
                    "active": False,
                    "status": "idle",
                    "scheduler_backend": self._backend,
                }
            return dict(self._active_context)

    def shutdown(self) -> None:
        self.stop()
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)

    def _loop(
        self,
        *,
        context: DashboardContext,
        event_source: str,
        event_path: str | None,
        interval_seconds: int,
    ) -> None:
        while not self._stop_event.wait(interval_seconds):
            self._tick(
                context=context,
                event_source=event_source,
                event_path=event_path,
                interval_seconds=interval_seconds,
            )

    def _tick(
        self,
        *,
        context: DashboardContext,
        event_source: str,
        event_path: str | None,
        interval_seconds: int,
    ) -> None:
        result = self.runner.submit(
            job_name="run-intraday-session",
            func=self.gateway.run_intraday_session,
            kwargs={
                "base_dir": str(context.base_dir),
                "profile": context.profile,
                "trade_date": context.trade_date,
                "verification_session_date": context.verification_session_date,
                "event_source": event_source,
                "event_path": event_path,
            },
            source="monitor",
            on_busy="skip",
        )
        with self._lock:
            if self._active_context is None:
                return
            self._active_context["last_triggered_at"] = _utc_now()
            self._active_context["last_submit_status"] = result["status"]
            self._active_context["last_job_id"] = result.get("job_id", "")
            self._active_context["next_run_at"] = self._next_run(interval_seconds)
            if not result.get("accepted"):
                active = result.get("active_job") or {}
                self._active_context["last_error"] = active.get("job_name", "") if result["status"] == "busy" else ""

    def _next_run(self, interval_seconds: int) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=interval_seconds)).isoformat()
