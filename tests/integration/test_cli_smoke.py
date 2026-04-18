from __future__ import annotations

import subprocess
import sys
import unittest

from tests.test_support import ROOT


class CliSmokeTest(unittest.TestCase):
    def test_run_daily_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "run-daily",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("provisional=3", result.stdout)
        self.assertIn("approved=1", result.stdout)

    def test_run_backtest_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "run-backtest",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--start-date",
                "2026-04-17",
                "--end-date",
                "2026-04-17",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("days=1", result.stdout)
        self.assertIn("approved=1", result.stdout)

    def test_reverify_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "re-verify",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("approved=1", result.stdout)
        self.assertIn("manual_review=0", result.stdout)

    def test_build_premarket_seed_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "build-premarket-seed",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("watchlist=2", result.stdout)

    def test_run_intraday_session_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "run-intraday-session",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
                "--event-source",
                "replay",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("events=6", result.stdout)
        self.assertIn("alerts=", result.stdout)

    def test_replay_session_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "replay-session",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
                "--event-source",
                "replay",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("events=6", result.stdout)
        self.assertIn("fingerprint=", result.stdout)

    def test_run_intraday_session_can_override_profile_source_mode(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "run-intraday-session",
                "--base-dir",
                str(ROOT),
                "--profile",
                "intraday_real_canary",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
                "--event-source",
                "replay",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("events=6", result.stdout)

    def test_re_evaluate_intraday_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "re-evaluate-intraday",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("re_evaluate_run_id=", result.stdout)
        self.assertIn("fingerprint=", result.stdout)

    def test_record_intraday_action_command_succeeds(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "run.py",
                "record-intraday-action",
                "--base-dir",
                str(ROOT),
                "--profile",
                "dev",
                "--trade-date",
                "2026-04-17",
                "--verification-session-date",
                "2026-04-20",
                "--operator-id",
                "cli-smoke",
                "--action-type",
                "acknowledge_alert",
                "--symbol",
                "SZSE.002463",
                "--event-time",
                "2026-04-17T09:35:00+08:00",
                "--alert-tier",
                "trigger",
                "--reason-code",
                "CLI_SMOKE_ACK",
                "--source-ref",
                "cli:test",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("action_id=", result.stdout)
        self.assertIn("acknowledge_alert", result.stdout)


if __name__ == "__main__":
    unittest.main()
