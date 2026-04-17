from __future__ import annotations

import unittest

from tests.test_support import ROOT  # noqa: F401

from auto_stock_pool.domain.enums import CandidateState
from auto_stock_pool.domain.models import CandidateRecord
from auto_stock_pool.orchestration.state import transition_candidate_state


class StateMachineTest(unittest.TestCase):
    def test_valid_transition(self) -> None:
        candidate = CandidateRecord(run_id="r1", trade_date="2026-04-17", symbol="SZSE.002463")
        transition_candidate_state(candidate, CandidateState.PASSED_PRIMARY)
        self.assertEqual(candidate.candidate_state, CandidateState.PASSED_PRIMARY)

    def test_invalid_transition_raises(self) -> None:
        candidate = CandidateRecord(
            run_id="r1",
            trade_date="2026-04-17",
            symbol="SZSE.002463",
            candidate_state=CandidateState.APPROVED,
        )
        with self.assertRaises(ValueError):
            transition_candidate_state(candidate, CandidateState.REJECTED)


if __name__ == "__main__":
    unittest.main()
