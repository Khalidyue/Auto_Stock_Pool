from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.test_support import ROOT

from auto_stock_pool.app.jobs import run_daily_job


class DailyPipelineIntegrationTest(unittest.TestCase):
    def test_daily_pipeline_outputs(self) -> None:
        result = run_daily_job(
            base_dir=ROOT,
            profile="dev",
            trade_date="2026-04-17",
            verification_session_date="2026-04-20",
        )
        self.assertEqual(len(result.provisional_candidates), 3)
        self.assertEqual(len(result.approved_candidates), 1)
        self.assertEqual(len(result.pending_candidates), 1)
        self.assertEqual(len(result.order_intents), 1)

        verified_path = ROOT / "runtime" / "candidates" / "verified_candidates_20260417.json"
        rejected_path = ROOT / "runtime" / "candidates" / "rejected_candidates_20260417.csv"
        manifest_path = ROOT / "runtime" / "manifests" / "run_manifest_20260417.json"
        self.assertTrue(verified_path.exists())
        self.assertTrue(rejected_path.exists())
        self.assertTrue(manifest_path.exists())

        payload = json.loads(verified_path.read_text(encoding="utf-8"))
        self.assertEqual(payload[0]["symbol"], "SZSE.002463")


if __name__ == "__main__":
    unittest.main()
