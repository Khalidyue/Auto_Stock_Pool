from __future__ import annotations

import unittest

from tests.test_support import ROOT

from auto_stock_pool.config.loader import load_app_config
from auto_stock_pool.domain.enums import CandidateState
from auto_stock_pool.domain.models import CandidateRecord
from auto_stock_pool.execution.intent_builder import build_order_intents, ensure_paper_execution_only


class ExecutionTest(unittest.TestCase):
    def test_paper_execution_guard(self) -> None:
        execution = load_app_config(ROOT, "dev").execution
        ensure_paper_execution_only(execution)

    def test_build_order_intents_only_for_approved(self) -> None:
        execution = load_app_config(ROOT, "dev").execution
        approved = CandidateRecord(
            run_id="r1",
            trade_date="2026-04-17",
            symbol="SZSE.002463",
            candidate_state=CandidateState.APPROVED,
        )
        pending = CandidateRecord(
            run_id="r1",
            trade_date="2026-04-17",
            symbol="SZSE.001309",
            candidate_state=CandidateState.PENDING_SECONDARY,
        )
        intents = build_order_intents([approved, pending], execution)
        self.assertEqual(len(intents), 1)
        self.assertEqual(intents[0].symbol, "SZSE.002463")


if __name__ == "__main__":
    unittest.main()
