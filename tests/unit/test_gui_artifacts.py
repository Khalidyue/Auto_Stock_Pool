from __future__ import annotations

import unittest

from tests.test_support import temporary_workspace

from auto_stock_pool.app.jobs import (
    build_premarket_seed_job,
    record_intraday_action_job,
    re_evaluate_intraday_job,
    run_daily_job,
    run_intraday_session_job,
)
from auto_stock_pool.gui.artifacts import ArtifactService
from auto_stock_pool.gui.context import DashboardContext


class GuiArtifactServiceTest(unittest.TestCase):
    def test_empty_workspace_returns_empty_state_payloads(self) -> None:
        with temporary_workspace() as workspace:
            service = ArtifactService(workspace)
            context = DashboardContext(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_source="replay",
            )
            self.assertFalse(service.get_premarket_payload(context)["available"])
            self.assertFalse(service.get_intraday_payload(context)["available"])
            self.assertFalse(service.get_operator_payload(context)["available"])
            self.assertFalse(service.get_replay_payload(context)["available"])

    def test_service_reads_generated_runtime_artifacts(self) -> None:
        with temporary_workspace() as workspace:
            trade_date = "2026-04-17"
            verification_session_date = "2026-04-20"
            run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date=trade_date,
                verification_session_date=verification_session_date,
            )
            build_premarket_seed_job(
                base_dir=workspace,
                profile="dev",
                trade_date=trade_date,
                verification_session_date=verification_session_date,
            )
            run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date=trade_date,
                verification_session_date=verification_session_date,
                event_source="replay",
            )
            record_intraday_action_job(
                base_dir=workspace,
                profile="dev",
                trade_date=trade_date,
                verification_session_date=verification_session_date,
                operator_id="gui-test",
                action_type="acknowledge_alert",
                symbol="SZSE.002463",
                event_time="2026-04-17T09:35:00+08:00",
                alert_tier="trigger",
                reason_codes=["GUI_TEST_ACK"],
                source_refs=["gui:test"],
                note="artifact smoke",
            )
            re_evaluate_intraday_job(
                base_dir=workspace,
                profile="dev",
                trade_date=trade_date,
                verification_session_date=verification_session_date,
            )

            service = ArtifactService(workspace)
            context = DashboardContext(
                base_dir=workspace,
                profile="dev",
                trade_date=trade_date,
                verification_session_date=verification_session_date,
                event_source="replay",
            )

            premarket = service.get_premarket_payload(context)
            intraday = service.get_intraday_payload(context)
            operator = service.get_operator_payload(context)
            replay_baseline = service.get_replay_payload(context, variant="baseline")
            replay_manual = service.get_replay_payload(context, variant="manual_re_evaluated")
            runs = service.get_runs_payload(
                context,
                runner_snapshot={"active": False, "current": None, "recent": []},
                monitor_status={"active": False, "status": "idle"},
            )

            self.assertTrue(premarket["available"])
            self.assertGreaterEqual(premarket["summary"]["watchlist_size"], 1)
            self.assertTrue(intraday["available"])
            self.assertGreaterEqual(intraday["summary"]["tracked_symbols"], 1)
            self.assertIn("state", intraday["provider_summary"])
            self.assertTrue(operator["available"])
            self.assertGreaterEqual(operator["summary"]["operator_action_count"], 1)
            self.assertTrue(replay_baseline["available"])
            self.assertTrue(replay_manual["available"])
            self.assertGreaterEqual(len(runs["registry"]), 1)
            self.assertIn("run_registry", runs["paths"])


if __name__ == "__main__":
    unittest.main()
