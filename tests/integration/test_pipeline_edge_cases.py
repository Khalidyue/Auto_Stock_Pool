from __future__ import annotations

import unittest

from tests.test_support import read_csv_rows, read_json, temporary_workspace, write_csv_rows, write_json

from auto_stock_pool.app.jobs import run_daily_job


class DailyPipelineEdgeCaseIntegrationTest(unittest.TestCase):
    def test_empty_verification_file_keeps_all_candidates_pending(self) -> None:
        with temporary_workspace() as workspace:
            verification_path = workspace / "tests" / "fixtures" / "source" / "verification.csv"
            fieldnames = list(read_csv_rows(verification_path)[0].keys())
            write_csv_rows(verification_path, [], fieldnames=fieldnames)

            result = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

        self.assertEqual(len(result.provisional_candidates), 3)
        self.assertEqual(len(result.approved_candidates), 0)
        self.assertEqual(len(result.pending_candidates), 3)
        self.assertEqual(len(result.order_intents), 0)

    def test_missing_announcements_does_not_break_current_pipeline(self) -> None:
        with temporary_workspace() as workspace:
            announcements_path = workspace / "tests" / "fixtures" / "source" / "announcements.json"
            write_json(announcements_path, [])

            result = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

        self.assertEqual(len(result.provisional_candidates), 3)
        self.assertEqual(len(result.approved_candidates), 1)
        self.assertEqual(len(result.pending_candidates), 1)

    def test_suspended_symbol_is_excluded_from_provisional_candidates(self) -> None:
        with temporary_workspace() as workspace:
            universe_path = workspace / "tests" / "fixtures" / "source" / "universe.csv"
            rows = read_csv_rows(universe_path)
            for row in rows:
                if row["symbol"] == "SZSE.002463":
                    row["is_suspended"] = "true"
            write_csv_rows(universe_path, rows)

            result = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

        symbols = {candidate.symbol for candidate in result.provisional_candidates}
        self.assertNotIn("SZSE.002463", symbols)
        self.assertEqual(len(result.approved_candidates), 0)

    def test_missing_capital_field_routes_candidate_to_manual_review(self) -> None:
        with temporary_workspace() as workspace:
            verification_path = workspace / "tests" / "fixtures" / "source" / "verification.csv"
            rows = read_csv_rows(verification_path)
            for row in rows:
                if row["symbol"] == "SZSE.002463":
                    row["volume_ratio_value"] = ""
            write_csv_rows(verification_path, rows)

            result = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

        self.assertEqual(len(result.approved_candidates), 0)
        self.assertEqual(len(result.manual_review_candidates), 1)
        self.assertEqual(result.manual_review_candidates[0].symbol, "SZSE.002463")

    def test_time_skewed_verification_rows_do_not_approve_candidates(self) -> None:
        with temporary_workspace() as workspace:
            verification_path = workspace / "tests" / "fixtures" / "source" / "verification.csv"
            rows = read_csv_rows(verification_path)
            for row in rows:
                row["verification_session_date"] = "2026-04-21"
            write_csv_rows(verification_path, rows)

            result = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )

            manifest_payload = read_json(workspace / "runtime" / "manifests" / "run_manifest_20260417.json")

        self.assertEqual(len(result.approved_candidates), 0)
        self.assertEqual(len(result.pending_candidates), 3)
        self.assertEqual(manifest_payload["status"], "DEGRADED")


if __name__ == "__main__":
    unittest.main()
