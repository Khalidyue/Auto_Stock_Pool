from __future__ import annotations

import unittest

from tests.test_support import read_json, temporary_workspace, write_jsonl

from auto_stock_pool.app.jobs import run_intraday_session_job


class IntradaySourcePolicyIntegrationTest(unittest.TestCase):
    def test_stale_event_is_recorded_but_does_not_emit_alert(self) -> None:
        with temporary_workspace() as workspace:
            event_path = workspace / "runtime" / "manual" / "stale_events.jsonl"
            write_jsonl(
                event_path,
                [
                    {
                        "event_id": "stale-1",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T09:31:00+08:00",
                        "ingest_time": "2026-04-17T09:40:00+08:00",
                        "event_type": "minute_bar",
                        "last_price": 37.1,
                        "reference_price": 34.8,
                        "volume_ratio": 3.2,
                        "turnover_pct": 1.8,
                        "flow_strength": 0.8,
                        "breakout_confirmed": True,
                        "source": "stale_fixture",
                    }
                ],
            )
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(event_path),
                event_source="replay",
            )

        self.assertEqual(len(result.alerts), 0)
        self.assertEqual(result.summary["boundary_rejection_counts"]["stale_events"], 1)
        self.assertEqual(result.frames[0].transition.to_state.value, "INVALIDATED")

    def test_out_of_order_event_is_rejected(self) -> None:
        with temporary_workspace() as workspace:
            event_path = workspace / "runtime" / "manual" / "out_of_order_events.jsonl"
            write_jsonl(
                event_path,
                [
                    {
                        "event_id": "oo-1",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T09:35:00+08:00",
                        "ingest_time": "2026-04-17T09:35:04+08:00",
                        "event_type": "minute_bar",
                        "last_price": 37.1,
                        "reference_price": 34.8,
                        "volume_ratio": 3.2,
                        "turnover_pct": 1.8,
                        "flow_strength": 0.8,
                        "breakout_confirmed": True,
                    },
                    {
                        "event_id": "oo-2",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T09:31:00+08:00",
                        "ingest_time": "2026-04-17T09:31:04+08:00",
                        "event_type": "minute_bar",
                        "last_price": 36.6,
                        "reference_price": 34.8,
                        "volume_ratio": 2.4,
                        "turnover_pct": 1.0,
                        "flow_strength": 0.4,
                        "breakout_confirmed": False,
                    },
                ],
            )
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(event_path),
                event_source="replay",
            )

        self.assertEqual(result.manifest.status.value, "DEGRADED")
        self.assertEqual(result.summary["boundary_rejection_counts"]["out_of_order_rejections"], 1)
        self.assertEqual(len(result.frames), 1)

    def test_midday_break_event_is_rejected(self) -> None:
        with temporary_workspace() as workspace:
            event_path = workspace / "runtime" / "manual" / "midday_events.jsonl"
            write_jsonl(
                event_path,
                [
                    {
                        "event_id": "midday-1",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T11:45:00+08:00",
                        "ingest_time": "2026-04-17T11:45:02+08:00",
                        "event_type": "minute_bar",
                        "last_price": 37.1,
                        "reference_price": 34.8,
                    }
                ],
            )
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(event_path),
                event_source="replay",
            )
            event_audit = read_json(workspace / "runtime" / "replay" / "intraday" / "event_audit_20260417.json")

        self.assertEqual(result.manifest.status.value, "BLOCKED")
        self.assertEqual(result.summary["boundary_rejection_counts"]["midday_rejections"], 1)
        self.assertEqual(event_audit[0]["decision"], "rejected")
        self.assertIn("MIDDAY_BREAK_EVENT", event_audit[0]["reason_codes"])

    def test_suspended_event_invalidates_state_without_trigger_alert(self) -> None:
        with temporary_workspace() as workspace:
            event_path = workspace / "runtime" / "manual" / "suspended_events.jsonl"
            write_jsonl(
                event_path,
                [
                    {
                        "event_id": "suspend-1",
                        "trade_date": "2026-04-17",
                        "symbol": "SZSE.002463",
                        "event_time": "2026-04-17T09:35:00+08:00",
                        "ingest_time": "2026-04-17T09:35:05+08:00",
                        "event_type": "minute_bar",
                        "last_price": 37.1,
                        "reference_price": 34.8,
                        "volume_ratio": 2.0,
                        "turnover_pct": 1.1,
                        "flow_strength": 0.6,
                        "breakout_confirmed": True,
                        "is_suspended": True,
                    }
                ],
            )
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_path=str(event_path),
                event_source="replay",
            )

        self.assertEqual(len(result.alerts), 0)
        self.assertEqual(result.frames[0].transition.to_state.value, "INVALIDATED")
        self.assertEqual(result.summary["boundary_rejection_counts"]["suspended_events"], 1)


if __name__ == "__main__":
    unittest.main()
