from __future__ import annotations

import unittest

from tests.test_support import read_csv_rows, read_json, temporary_workspace, write_csv_rows

from auto_stock_pool.app.jobs import reverify_manual_review_job, run_daily_job


class ManualReviewReverifyIntegrationTest(unittest.TestCase):
    def test_manual_import_reverify_updates_status(self) -> None:
        with temporary_workspace() as workspace:
            verification_path = workspace / "tests" / "fixtures" / "source" / "verification.csv"
            original_rows = read_csv_rows(verification_path)
            rows = [dict(row) for row in original_rows]
            for row in rows:
                if row["symbol"] == "SZSE.002463":
                    row["volume_ratio_value"] = ""
            write_csv_rows(verification_path, rows)

            first = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

            write_csv_rows(verification_path, original_rows, fieldnames=list(original_rows[0].keys()))
            second = reverify_manual_review_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

            review_payload = read_json(workspace / "runtime" / "reviews" / "manual_review_queue_20260417.json")
            transition_payload = read_json(
                workspace / "runtime" / "reviews" / "manual_review_transition_20260417_20260420.json"
            )

        self.assertEqual(len(first.manual_review_candidates), 1)
        self.assertEqual(first.manual_review_candidates[0].symbol, "SZSE.002463")
        self.assertEqual(len(second.approved_candidates), 1)
        self.assertEqual(second.approved_candidates[0].symbol, "SZSE.002463")
        self.assertNotIn("SZSE.002463", {item["symbol"] for item in review_payload["items"]})
        self.assertGreaterEqual(transition_payload["counts"]["resolved_approved"], 1)
        transition_rows = [item for item in transition_payload["transitions"] if item["symbol"] == "SZSE.002463"]
        self.assertTrue(transition_rows)
        self.assertEqual(transition_rows[0]["to_state"], "APPROVED")

    def test_same_trade_date_rerun_is_idempotent_and_explainable(self) -> None:
        with temporary_workspace() as workspace:
            first = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            first_summary = read_json(
                workspace / "runtime" / "logs" / "run_summaries" / "run-daily_2026-04-17_2026-04-20.json"
            )
            first_review = read_json(workspace / "runtime" / "reviews" / "manual_review_queue_20260417.json")

            second = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            second_summary = read_json(
                workspace / "runtime" / "logs" / "run_summaries" / "run-daily_2026-04-17_2026-04-20.json"
            )
            second_review = read_json(workspace / "runtime" / "reviews" / "manual_review_queue_20260417.json")
            transition = read_json(workspace / "runtime" / "reviews" / "manual_review_transition_20260417_20260420.json")

        self.assertEqual(len(first.approved_candidates), len(second.approved_candidates))
        self.assertEqual(first_summary["result_overview"], second_summary["result_overview"])
        self.assertEqual(first_summary["provider_health"], second_summary["provider_health"])
        self.assertEqual(first_review["items"], second_review["items"])
        self.assertFalse(first_review["summary"]["idempotent_replay"])
        self.assertTrue(second_review["summary"]["idempotent_replay"])
        self.assertTrue(transition["idempotent_replay"])
        self.assertEqual(transition["counts"]["still_pending"], 1)


if __name__ == "__main__":
    unittest.main()
