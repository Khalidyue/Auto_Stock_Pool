from __future__ import annotations

import unittest

from tests.test_support import read_json, temporary_workspace

from auto_stock_pool.app.jobs import build_premarket_seed_job, run_intraday_session_job


class IntradaySessionIntegrationTest(unittest.TestCase):
    def test_build_premarket_seed_outputs_session_seed(self) -> None:
        with temporary_workspace() as workspace:
            result = build_premarket_seed_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            self.assertGreaterEqual(len(result.session_seed.records), 2)
            seed_path = workspace / "runtime" / "candidates" / "session_seed_20260417.json"
            self.assertTrue(seed_path.exists())
            payload = read_json(seed_path)
            self.assertEqual(payload["trade_date"], "2026-04-17")
            self.assertIn("records", payload)

    def test_intraday_session_emits_trigger_and_defense_alerts(self) -> None:
        with temporary_workspace() as workspace:
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            self.assertEqual(result.manifest.status.value, "SUCCEEDED")
            alert_tiers = [alert.alert_tier.value for alert in result.alerts]
            self.assertIn("watch", alert_tiers)
            self.assertIn("trigger", alert_tiers)
            self.assertIn("defense", alert_tiers)
            frames_path = workspace / "runtime" / "replay" / "intraday" / "session_frames_20260417.jsonl"
            self.assertTrue(frames_path.exists())
            manifest_path = workspace / "runtime" / "manifests" / "intraday_session_manifest_20260417.json"
            self.assertTrue(manifest_path.exists())
            operator_queue_path = workspace / "runtime" / "reviews" / "intraday" / "operator_queue_20260417.json"
            alert_status_path = workspace / "runtime" / "reviews" / "intraday" / "alert_status_20260417.json"
            decision_summary_path = workspace / "runtime" / "reviews" / "intraday" / "decision_summary_20260417.json"
            recommendations_path = workspace / "runtime" / "reviews" / "intraday" / "session_recommendations_20260417.json"
            suppressed_path = workspace / "runtime" / "reviews" / "intraday" / "suppressed_alerts_20260417.json"
            self.assertTrue(operator_queue_path.exists())
            self.assertTrue(alert_status_path.exists())
            self.assertTrue(decision_summary_path.exists())
            self.assertTrue(recommendations_path.exists())
            self.assertTrue(suppressed_path.exists())
            alert_status = read_json(alert_status_path)
            decision_summary = read_json(decision_summary_path)
            self.assertGreaterEqual(len(alert_status["items"]), 1)
            self.assertIn("candidate_alert_count_before_policy", decision_summary)
