from __future__ import annotations

import unittest

from tests.test_support import read_json, read_jsonl, temporary_workspace, write_jsonl

from auto_stock_pool.app.jobs import run_intraday_session_job


class IntradayDecisionOutputIntegrationTest(unittest.TestCase):
    def test_cooldown_suppresses_same_symbol_same_alert_type(self) -> None:
        with temporary_workspace() as workspace:
            fixture_path = workspace / "tests" / "fixtures" / "intraday" / "session_events_20260417.jsonl"
            rows = read_jsonl(fixture_path)
            duplicate = dict(rows[3])
            duplicate["event_id"] = "evt-001309-0940"
            duplicate["event_time"] = "2026-04-17T09:40:00+08:00"
            duplicate["ingest_time"] = "2026-04-17T09:40:05+08:00"
            event_path = workspace / "runtime" / "manual" / "cooldown_intraday.jsonl"
            combined = rows + [duplicate]
            combined.sort(key=lambda row: (row["event_time"], row["symbol"], row["event_id"]))
            write_jsonl(event_path, combined)

            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(event_path),
                event_source="replay",
            )
            decision_summary = read_json(workspace / "runtime" / "reviews" / "intraday" / "decision_summary_20260417.json")

        suppressed = [
            alert for alert in result.suppressed_alerts
            if alert.symbol == "SZSE.001309" and alert.alert_type.value == "watch_alert"
        ]
        self.assertGreaterEqual(len(suppressed), 1)
        self.assertTrue(any("ALERT_COOLDOWN_ACTIVE" in alert.reason_codes for alert in suppressed))
        self.assertGreaterEqual(decision_summary["cooldown_suppressed_count"], 1)

    def test_dedupe_blocks_same_type_after_cooldown_without_escalation(self) -> None:
        with temporary_workspace() as workspace:
            fixture_path = workspace / "tests" / "fixtures" / "intraday" / "session_events_20260417.jsonl"
            rows = read_jsonl(fixture_path)
            duplicate = dict(rows[3])
            duplicate["event_id"] = "evt-001309-0946"
            duplicate["event_time"] = "2026-04-17T09:46:00+08:00"
            duplicate["ingest_time"] = "2026-04-17T09:46:05+08:00"
            duplicate["last_price"] = 53.58
            duplicate["high"] = 53.62
            duplicate["low"] = 53.4
            duplicate["volume_ratio"] = 2.65
            duplicate["flow_strength"] = 0.56
            event_path = workspace / "runtime" / "manual" / "dedupe_intraday.jsonl"
            write_jsonl(event_path, rows + [duplicate])

            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(event_path),
                event_source="replay",
            )

        deduped = [
            alert for alert in result.suppressed_alerts
            if alert.symbol == "SZSE.001309" and "ALERT_DEDUPE_SUPPRESSED" in alert.reason_codes
        ]
        self.assertGreaterEqual(len(deduped), 1)

    def test_state_upgrade_and_risk_worsen_drive_decision_outputs(self) -> None:
        with temporary_workspace() as workspace:
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_source="replay",
            )

        trigger_frame = next(
            frame for frame in result.frames
            if frame.symbol == "SZSE.002463" and frame.event.event_time == "2026-04-17T09:35:00+08:00"
        )
        defense_frame = next(
            frame for frame in result.frames
            if frame.symbol == "SZSE.002463" and frame.event.event_time == "2026-04-17T10:10:00+08:00"
        )
        self.assertTrue(trigger_frame.alert_decision.should_emit)
        self.assertEqual(trigger_frame.alert_decision.alert_type.value, "trigger_alert")
        self.assertTrue(trigger_frame.decision_trace.escalation_decision["state_upgrade"])
        self.assertTrue(defense_frame.alert_decision.should_emit)
        self.assertEqual(defense_frame.alert_decision.alert_type.value, "defense_alert")
        self.assertTrue(defense_frame.decision_trace.escalation_decision["risk_worsened"])

    def test_recommendation_matches_state_and_remains_paper_only(self) -> None:
        with temporary_workspace() as workspace:
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_source="replay",
            )

        self.assertTrue(result.recommendations)
        for recommendation in result.recommendations:
            self.assertEqual(recommendation.disclaimer, "paper-only / semi-auto suggestion only")
            self.assertEqual(
                recommendation.score_snapshot["total_score"],
                next(
                    frame.score_snapshot.total_score
                    for frame in result.frames
                    if frame.event.event_id == recommendation.event_id
                ),
            )
            if recommendation.signal_state.value == "TRIGGERED":
                self.assertEqual(recommendation.recommendation_type.value, "trigger_confirm_attention")
            if recommendation.signal_state.value == "INVALIDATED":
                self.assertNotEqual(recommendation.recommendation_type.value, "near_trigger_prepare")


if __name__ == "__main__":
    unittest.main()
