from __future__ import annotations

import unittest

from tests.test_support import ROOT

from auto_stock_pool.config.loader import load_app_config
from auto_stock_pool.domain.enums import CandidateState
from auto_stock_pool.domain.models import CandidateRecord, SecondaryVerificationRecord
from auto_stock_pool.gate.verifier import SecondaryGateVerifier


class GateVerifierTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_app_config(ROOT, "dev").strategy
        self.verifier = SecondaryGateVerifier(self.config)

    def test_overextended_candidate_is_rejected(self) -> None:
        candidate = CandidateRecord(
            run_id="r1",
            trade_date="2026-04-17",
            symbol="SZSE.300037",
            candidate_state=CandidateState.PENDING_SECONDARY,
        )
        record = SecondaryVerificationRecord(
            candidate_run_id="r1",
            instrument_id="SZSE.300037",
            selection_trade_date="2026-04-17",
            verification_session_date="2026-04-20",
            status="pending",
            verification_source_group="terminal_a",
            verified_fields={
                "price_up_with_volume": True,
                "volume_ratio_value": 1.9,
                "turnover_rate_value": 0.061,
                "main_force_net_inflow_5d": 8000000,
                "northbound_holding_change_5d": -400000,
                "capital_field_source_confidence": 0.95,
                "close_value": 33.2,
                "ma_5": 29.72,
                "ma_10": 27.44,
                "ma_20": 24.96,
                "ma_bullish_alignment": True,
                "breakout_platform_flag": True,
                "breakout_confirmed_by_volume": True,
                "consecutive_large_gain_days": 3,
                "technical_field_source_confidence": 0.95,
            },
        )
        result = self.verifier.run([candidate], [record])
        self.assertEqual(len(result.rejected), 1)
        self.assertEqual(result.rejected[0].candidate_state, CandidateState.REJECTED)

    def test_missing_fields_goes_manual_review(self) -> None:
        candidate = CandidateRecord(
            run_id="r1",
            trade_date="2026-04-17",
            symbol="SZSE.002463",
            candidate_state=CandidateState.PENDING_SECONDARY,
        )
        record = SecondaryVerificationRecord(
            candidate_run_id="r1",
            instrument_id="SZSE.002463",
            selection_trade_date="2026-04-17",
            verification_session_date="2026-04-20",
            status="pending",
            verification_source_group="terminal_a",
            verified_fields={"price_up_with_volume": True},
        )
        result = self.verifier.run([candidate], [record])
        self.assertEqual(len(result.manual_review), 1)
        self.assertEqual(result.manual_review[0].candidate_state, CandidateState.MANUAL_REVIEW_REQUIRED)


if __name__ == "__main__":
    unittest.main()
