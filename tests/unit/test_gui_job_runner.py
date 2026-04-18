from __future__ import annotations

import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock

from tests import test_support as _test_support  # noqa: F401

from auto_stock_pool.gui.context import DashboardContext
from auto_stock_pool.gui.job_runner import JobRunner
from auto_stock_pool.gui.monitor import MonitorManager


class GuiJobRunnerTest(unittest.TestCase):
    def test_runner_enforces_single_flight_busy_and_skip(self) -> None:
        runner = JobRunner()
        release = Event()

        def slow_job(**_: object) -> dict[str, object]:
            release.wait(timeout=2.0)
            return {"status": "ok"}

        try:
            first = runner.submit(job_name="run-daily", func=slow_job, kwargs={"base_dir": "."})
            self.assertTrue(first["accepted"])
            for _ in range(100):
                current = runner.current_job()
                if current and current["status"] in {"queued", "running"}:
                    break
                time.sleep(0.01)

            second = runner.submit(job_name="run-backtest", func=slow_job, kwargs={"base_dir": "."})
            skipped = runner.submit(
                job_name="run-intraday-session",
                func=slow_job,
                kwargs={"base_dir": "."},
                on_busy="skip",
            )

            self.assertFalse(second["accepted"])
            self.assertEqual(second["status"], "busy")
            self.assertFalse(skipped["accepted"])
            self.assertEqual(skipped["status"], "skipped")

            release.set()
            for _ in range(200):
                snapshot = runner.snapshot()
                if not snapshot["active"]:
                    break
                time.sleep(0.01)

            snapshot = runner.snapshot()
            self.assertFalse(snapshot["active"])
            self.assertEqual(snapshot["recent"][0]["status"], "succeeded")
        finally:
            release.set()
            runner.shutdown()

    def test_runner_records_failures(self) -> None:
        runner = JobRunner()

        def broken_job(**_: object) -> dict[str, object]:
            raise ValueError("boom")

        try:
            result = runner.submit(job_name="run-daily", func=broken_job, kwargs={"base_dir": "."})
            self.assertTrue(result["accepted"])
            for _ in range(100):
                snapshot = runner.snapshot()
                if not snapshot["active"]:
                    break
                time.sleep(0.01)
            snapshot = runner.snapshot()
            self.assertEqual(snapshot["recent"][0]["status"], "failed")
            self.assertEqual(snapshot["recent"][0]["error"]["type"], "ValueError")
        finally:
            runner.shutdown()


class GuiMonitorManagerTest(unittest.TestCase):
    def test_real_monitor_requires_canary_profile(self) -> None:
        runner = Mock()
        gateway = Mock()
        monitor = MonitorManager(runner=runner, gateway=gateway)
        context = DashboardContext(
            base_dir=Path("."),
            profile="dev",
            trade_date="2026-04-17",
            verification_session_date="2026-04-20",
            event_source="replay",
        )
        try:
            with self.assertRaises(ValueError):
                monitor.start(context=context, interval_seconds=60, event_source="real")
        finally:
            monitor.shutdown()

    def test_monitor_tick_marks_skipped_when_runner_is_busy(self) -> None:
        runner = Mock()
        runner.submit.return_value = {
            "accepted": False,
            "status": "skipped",
            "active_job": {"job_name": "run-daily"},
        }
        gateway = Mock()
        monitor = MonitorManager(runner=runner, gateway=gateway)
        context = DashboardContext(
            base_dir=Path("."),
            profile="dev",
            trade_date="2026-04-17",
            verification_session_date="2026-04-20",
            event_source="replay",
        )
        try:
            monitor.start(context=context, interval_seconds=60, event_source="replay")
            monitor._tick(context=context, event_source="replay", event_path=None, interval_seconds=60)
            status = monitor.status()
            self.assertEqual(status["last_submit_status"], "skipped")
            self.assertEqual(status["status"], "running")
        finally:
            monitor.shutdown()


if __name__ == "__main__":
    unittest.main()
