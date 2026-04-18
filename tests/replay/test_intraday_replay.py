from __future__ import annotations

import unittest

from tests.test_support import read_jsonl, temporary_workspace

from auto_stock_pool.app.jobs import replay_session_job, run_intraday_session_job


class IntradayReplayTest(unittest.TestCase):
    def test_replay_session_is_deterministic_for_same_fixture(self) -> None:
        with temporary_workspace() as workspace:
            session_result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            replay_result = replay_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            self.assertEqual(
                session_result.summary["result_fingerprint"],
                replay_result.summary["result_fingerprint"],
            )
            self.assertEqual(len(session_result.alerts), len(replay_result.alerts))
            self.assertEqual(session_result.decision_summary, replay_result.decision_summary)
            canonical_events_path = workspace / "runtime" / "replay" / "intraday" / "canonical_intraday_events_20260417.jsonl"
            self.assertTrue(canonical_events_path.exists())
            canonical_events = read_jsonl(canonical_events_path)
            self.assertEqual(len(canonical_events), session_result.summary["events_processed"])
            frame_rows = read_jsonl(workspace / "runtime" / "replay" / "intraday" / "session_frames_20260417.jsonl")
            self.assertIn("static_component_breakdown", frame_rows[0]["score_snapshot"])
            self.assertIn("dynamic_component_breakdown", frame_rows[0]["score_snapshot"])
            self.assertIn("penalty_breakdown", frame_rows[0]["score_snapshot"])
            self.assertIn("delta_explanation", frame_rows[0]["score_snapshot"])
            self.assertIn("decision_trace", frame_rows[0])
            self.assertIn("suppression_decision", frame_rows[0]["alert_decision"])
