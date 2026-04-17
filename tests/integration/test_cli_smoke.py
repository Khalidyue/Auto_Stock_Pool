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


if __name__ == "__main__":
    unittest.main()
