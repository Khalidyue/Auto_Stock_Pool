from __future__ import annotations

import unittest

from tests.test_support import read_json, read_jsonl, temporary_workspace, write_jsonl

from auto_stock_pool.app.jobs import (
    re_evaluate_intraday_job,
    record_intraday_action_job,
    run_intraday_session_job,
)


class IntradayOperatorReviewIntegrationTest(unittest.TestCase):
    def test_manual_event_import_re_evaluates_intraday_decision_path(self) -> None:
        with temporary_workspace() as workspace:
            base_event_path = workspace / "runtime" / "manual" / "base_intraday_events.jsonl"
            manual_event_path = workspace / "runtime" / "manual" / "intraday_events_20260417.jsonl"
            write_jsonl(
                base_event_path,
                [
                    {
                        "event_id": "base-002463-0931",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T09:31:00+08:00",
                        "ingest_time": "2026-04-17T09:31:04+08:00",
                        "event_type": "minute_bar",
                        "last_price": 35.10,
                        "reference_price": 34.80,
                        "volume_ratio": 1.10,
                        "turnover_pct": 0.50,
                        "flow_strength": 0.20,
                        "breakout_confirmed": False,
                        "source": "base_fixture",
                        "source_refs": ["base_fixture:0931"],
                    }
                ],
            )
            write_jsonl(
                manual_event_path,
                [
                    {
                        "event_id": "manual-002463-0936",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T09:36:00+08:00",
                        "ingest_time": "2026-04-17T09:36:10+08:00",
                        "event_type": "minute_bar",
                        "last_price": 37.20,
                        "reference_price": 34.80,
                        "volume_ratio": 3.80,
                        "turnover_pct": 2.10,
                        "flow_strength": 0.92,
                        "breakout_confirmed": True,
                        "source": "manual_intraday_import",
                        "source_refs": ["operator:desk", "manual_event_import:test"],
                        "reason_codes": ["MANUAL_EVENT_IMPORT"],
                        "operator_id": "desk-1",
                        "action_ts": "2026-04-17T09:36:20+08:00",
                    }
                ],
            )

            result = re_evaluate_intraday_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(base_event_path),
                manual_event_path=str(manual_event_path),
            )
            diff_payload = read_json(workspace / "runtime" / "reviews" / "intraday" / "manual_replay_diff_20260417.json")
            manual_input_payload = read_json(workspace / "runtime" / "reviews" / "intraday" / "manual_input_summary_20260417.json")

        self.assertTrue(any(alert.alert_tier.value == "trigger" for alert in result.alerts))
        self.assertEqual(manual_input_payload["summary"]["manual_event_count"], 1)
        self.assertGreaterEqual(diff_payload["summary"]["new_alert_count"], 1)
        self.assertTrue(diff_payload["summary"]["changed"])

    def test_recorded_operator_action_is_reflected_in_alert_status_artifact(self) -> None:
        with temporary_workspace() as workspace:
            run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_source="replay",
            )
            action = record_intraday_action_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                operator_id="desk-1",
                action_type="acknowledge_alert",
                symbol="SZSE.002463",
                event_time="2026-04-17T09:35:00+08:00",
                alert_tier="trigger",
                reason_codes=["OPERATOR_CONFIRMED_BREAKOUT"],
                source_refs=["operator_note:desk-1"],
                note="confirmed after news scan",
            )
            re_evaluate_intraday_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            alert_status = read_json(workspace / "runtime" / "reviews" / "intraday" / "alert_status_20260417.json")
            action_log = read_jsonl(workspace / "runtime" / "reviews" / "intraday" / "operator_actions_20260417.jsonl")

        matching = [
            row for row in alert_status["items"]
            if row["symbol"] == "SZSE.002463"
            and row["event_time"] == "2026-04-17T09:35:00+08:00"
            and row["alert_tier"] == "trigger"
        ]
        self.assertEqual(action["action_type"], "acknowledge_alert")
        self.assertEqual(len(action_log), 1)
        self.assertEqual(action_log[0]["action_id"], action["action_id"])
        self.assertEqual(matching[0]["operator_status"], "ACKNOWLEDGED")
        self.assertIn("OPERATOR_CONFIRMED_BREAKOUT", matching[0]["operator_reason_codes"])

    def test_operator_suppress_blocks_same_type_output_after_re_evaluate(self) -> None:
        with temporary_workspace() as workspace:
            run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_source="replay",
            )
            record_intraday_action_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                operator_id="desk-1",
                action_type="suppress_alert",
                symbol="SZSE.002463",
                event_time="2026-04-17T09:35:00+08:00",
                alert_tier="trigger",
                reason_codes=["OPERATOR_SUPPRESS_TRIGGER"],
                source_refs=["operator_note:desk-1"],
                note="desk requested silence on same-type trigger until reopen",
            )
            result = re_evaluate_intraday_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            alert_status = read_json(workspace / "runtime" / "reviews" / "intraday" / "alert_status_20260417.json")

        matching = [
            row for row in alert_status["items"]
            if row["symbol"] == "SZSE.002463" and row["alert_tier"] == "trigger"
        ]
        self.assertTrue(any(row["operator_status"] == "SUPPRESSED_BY_OPERATOR" for row in matching))
        self.assertTrue(
            any(
                alert.symbol == "SZSE.002463"
                and alert.alert_tier.value == "trigger"
                and "OPERATOR_ALERT_SUPPRESSION_ACTIVE" in alert.reason_codes
                for alert in result.suppressed_alerts
            )
        )


if __name__ == "__main__":
    unittest.main()
