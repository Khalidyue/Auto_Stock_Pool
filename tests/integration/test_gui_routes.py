from __future__ import annotations

import importlib.util
import unittest
from unittest.mock import Mock

from tests.test_support import temporary_workspace

from auto_stock_pool.gui.app import create_app


@unittest.skipUnless(importlib.util.find_spec("flask"), "Flask is not installed in this environment.")
class GuiRouteIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_context = temporary_workspace()
        self.workspace = self.workspace_context.__enter__()
        self.app = create_app(
            base_dir=self.workspace,
            profile="dev",
            trade_date="2026-04-17",
            verification_session_date="2026-04-20",
            event_source="replay",
        )
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.app.extensions["dashboard_monitor"].shutdown()
        self.app.extensions["dashboard_runner"].shutdown()
        self.workspace_context.__exit__(None, None, None)

    def test_pages_and_get_apis_return_200(self) -> None:
        pages = ["/premarket", "/intraday", "/alerts", "/operator", "/replay", "/runs"]
        apis = [
            "/api/context",
            "/api/premarket",
            "/api/intraday",
            "/api/alerts",
            "/api/operator",
            "/api/replay",
            "/api/runs",
            "/api/monitor/status",
        ]
        for path in pages + apis:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, msg=path)

    def test_post_job_routes_delegate_to_runner(self) -> None:
        runner = self.app.extensions["dashboard_runner"]
        runner.submit = Mock(
            return_value={
                "accepted": True,
                "status": "accepted",
                "job_id": "job-1",
                "job_name": "run-daily",
            }
        )
        response = self.client.post(
            "/api/jobs/run-daily",
            data={
                "base_dir": str(self.workspace),
                "profile": "dev",
                "trade_date": "2026-04-17",
                "verification_session_date": "2026-04-20",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        runner.submit.assert_called_once()

    def test_post_record_action_and_monitor_routes(self) -> None:
        runner = self.app.extensions["dashboard_runner"]
        runner.submit = Mock(
            return_value={
                "accepted": True,
                "status": "accepted",
                "job_id": "job-2",
                "job_name": "record-intraday-action",
            }
        )
        monitor = self.app.extensions["dashboard_monitor"]
        monitor.start = Mock(return_value={"active": True, "status": "running", "event_source": "replay"})
        monitor.stop = Mock(return_value={"active": False, "status": "stopped"})

        action_response = self.client.post(
            "/api/jobs/record-intraday-action",
            data={
                "base_dir": str(self.workspace),
                "profile": "dev",
                "trade_date": "2026-04-17",
                "verification_session_date": "2026-04-20",
                "operator_id": "desk-1",
                "action_type": "acknowledge_alert",
                "symbol": "SZSE.002463",
                "event_time": "2026-04-17T09:35:00+08:00",
                "alert_tier": "trigger",
                "reason_codes_text": "GUI_ACK",
                "source_refs_text": "gui:test",
            },
        )
        self.assertEqual(action_response.status_code, 200)
        self.assertTrue(action_response.get_json()["ok"])

        start_response = self.client.post(
            "/api/monitor/start",
            data={
                "base_dir": str(self.workspace),
                "profile": "dev",
                "trade_date": "2026-04-17",
                "verification_session_date": "2026-04-20",
                "monitor_event_source": "replay",
                "interval_seconds": "60",
            },
        )
        self.assertEqual(start_response.status_code, 200)
        self.assertTrue(start_response.get_json()["ok"])

        stop_response = self.client.post("/api/monitor/stop")
        self.assertEqual(stop_response.status_code, 200)
        self.assertTrue(stop_response.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
