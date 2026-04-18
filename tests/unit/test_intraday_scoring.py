from __future__ import annotations

import unittest

from tests.test_support import ROOT

from auto_stock_pool.config.loader import load_app_config
from auto_stock_pool.intraday.models import MarketState, SessionSeedRecord, SignalState
from auto_stock_pool.intraday.scoring.engine import CompositeScoreEngine


def _market_state(
    *,
    event_time: str,
    last_price: float,
    session_high: float,
    session_low: float,
    session_vwap: float,
    pullback_from_high_pct: float,
    last_vs_vwap_pct: float,
    local_break_level: float,
    local_break_distance_pct: float,
    event_count: int,
    vwap_hold: bool,
    local_break_confirm: bool,
    vol_surge: bool,
    turnover_ok: bool,
    first_open_reseal: bool,
    second_open_fail: bool,
    is_stale: bool = False,
    is_suspended: bool = False,
) -> MarketState:
    return MarketState(
        symbol="SZSE.002463",
        trade_date="2026-04-17",
        event_time=event_time,
        ingest_time=event_time,
        last_price=last_price,
        reference_price=34.8,
        session_open=35.9,
        session_high=session_high,
        session_low=session_low,
        session_vwap=session_vwap,
        vwap_proxy=False,
        cumulative_volume=100000.0 * event_count,
        cumulative_amount=session_vwap * 100000.0 * event_count,
        price_change_pct=round(((last_price / 34.8) - 1.0) * 100.0, 4),
        last_vs_vwap_pct=last_vs_vwap_pct,
        local_break_level=local_break_level,
        local_break_distance_pct=local_break_distance_pct,
        pullback_from_high_pct=pullback_from_high_pct,
        volume_ratio=3.2 if vol_surge else 1.2,
        turnover_pct=1.6 if turnover_ok else 0.5,
        flow_strength=0.7,
        breakout_confirmed=local_break_confirm,
        vwap_hold=vwap_hold,
        local_break_confirm=local_break_confirm,
        vol_surge=vol_surge,
        turnover_ok=turnover_ok,
        first_open_reseal=first_open_reseal,
        second_open_fail=second_open_fail,
        is_suspended=is_suspended,
        is_stale=is_stale,
        event_count=event_count,
        source="unit_test",
        source_refs=["unit:test"],
    )


class IntradayScoringTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_app_config(ROOT, "dev")
        self.engine = CompositeScoreEngine(self.config)
        self.seed = SessionSeedRecord(
            symbol="SZSE.002463",
            seed_tier="core",
            candidate_state="APPROVED",
            static_score=83.2167,
            static_score_breakdown={
                "performance": 66.4333,
                "capital": 100.0,
                "technical": 100.0,
                "total": 83.2167,
            },
        )

    def test_score_snapshot_has_split_breakdowns_and_delta(self) -> None:
        previous_market = _market_state(
            event_time="2026-04-17T09:31:00+08:00",
            last_price=36.2,
            session_high=36.3,
            session_low=35.7,
            session_vwap=35.83,
            pullback_from_high_pct=0.2747,
            last_vs_vwap_pct=1.0331,
            local_break_level=35.9,
            local_break_distance_pct=0.8357,
            event_count=1,
            vwap_hold=True,
            local_break_confirm=False,
            vol_surge=True,
            turnover_ok=True,
            first_open_reseal=True,
            second_open_fail=False,
        )
        previous_snapshot = self.engine.update(self.seed, previous_market, SignalState.WATCH)
        current_market = _market_state(
            event_time="2026-04-17T09:35:00+08:00",
            last_price=37.1,
            session_high=37.2,
            session_low=35.7,
            session_vwap=36.26,
            pullback_from_high_pct=0.2688,
            last_vs_vwap_pct=2.3166,
            local_break_level=36.3,
            local_break_distance_pct=2.2039,
            event_count=2,
            vwap_hold=True,
            local_break_confirm=True,
            vol_surge=True,
            turnover_ok=True,
            first_open_reseal=True,
            second_open_fail=False,
        )
        current_snapshot = self.engine.update(
            self.seed,
            current_market,
            SignalState.TRIGGERED,
            previous_snapshot=previous_snapshot,
        )

        self.assertIn("performance", current_snapshot.static_component_breakdown)
        self.assertIn("capital", current_snapshot.static_component_breakdown)
        self.assertIn("technical", current_snapshot.static_component_breakdown)
        self.assertIn("VWAP_HOLD", current_snapshot.dynamic_component_breakdown)
        self.assertIn("LOCAL_BREAK_CONFIRM", current_snapshot.dynamic_component_breakdown)
        self.assertIn("SECOND_OPEN_FAIL", current_snapshot.penalty_breakdown)
        self.assertIsNotNone(current_snapshot.previous_total_score)
        self.assertNotEqual(current_snapshot.score_delta, 0.0)
        self.assertTrue(any(item.startswith("TOTAL ") for item in current_snapshot.delta_explanation))

    def test_first_open_reseal_and_local_break_confirm_raise_score(self) -> None:
        base_market = _market_state(
            event_time="2026-04-17T09:33:00+08:00",
            last_price=36.1,
            session_high=36.2,
            session_low=35.95,
            session_vwap=36.0,
            pullback_from_high_pct=0.2762,
            last_vs_vwap_pct=0.2778,
            local_break_level=36.1,
            local_break_distance_pct=0.0,
            event_count=2,
            vwap_hold=True,
            local_break_confirm=False,
            vol_surge=False,
            turnover_ok=False,
            first_open_reseal=False,
            second_open_fail=False,
        )
        signal_market = _market_state(
            event_time="2026-04-17T09:35:00+08:00",
            last_price=37.1,
            session_high=37.2,
            session_low=35.7,
            session_vwap=36.26,
            pullback_from_high_pct=0.2688,
            last_vs_vwap_pct=2.3166,
            local_break_level=36.3,
            local_break_distance_pct=2.2039,
            event_count=2,
            vwap_hold=True,
            local_break_confirm=True,
            vol_surge=True,
            turnover_ok=True,
            first_open_reseal=True,
            second_open_fail=False,
        )
        base_snapshot = self.engine.update(self.seed, base_market, SignalState.WATCH)
        signal_snapshot = self.engine.update(self.seed, signal_market, SignalState.TRIGGERED)

        self.assertGreater(signal_snapshot.total_score, base_snapshot.total_score)
        self.assertGreater(signal_snapshot.dynamic_component_breakdown["LOCAL_BREAK_CONFIRM"], 0.0)
        self.assertGreater(signal_snapshot.dynamic_component_breakdown["FIRST_OPEN_RESEAL"], 0.0)
        self.assertIn("LOCAL_BREAK_CONFIRM_ACTIVE", signal_snapshot.reason_codes)
        self.assertIn("FIRST_OPEN_RESEAL_ACTIVE", signal_snapshot.reason_codes)

    def test_second_open_fail_penalty_reduces_score(self) -> None:
        strong_market = _market_state(
            event_time="2026-04-17T09:35:00+08:00",
            last_price=37.1,
            session_high=37.2,
            session_low=35.7,
            session_vwap=36.26,
            pullback_from_high_pct=0.2688,
            last_vs_vwap_pct=2.3166,
            local_break_level=36.3,
            local_break_distance_pct=2.2039,
            event_count=2,
            vwap_hold=True,
            local_break_confirm=True,
            vol_surge=True,
            turnover_ok=True,
            first_open_reseal=True,
            second_open_fail=False,
        )
        fail_market = _market_state(
            event_time="2026-04-17T10:10:00+08:00",
            last_price=35.95,
            session_high=37.2,
            session_low=35.7,
            session_vwap=36.14,
            pullback_from_high_pct=3.3602,
            last_vs_vwap_pct=-0.5257,
            local_break_level=37.2,
            local_break_distance_pct=-3.3602,
            event_count=3,
            vwap_hold=False,
            local_break_confirm=False,
            vol_surge=True,
            turnover_ok=True,
            first_open_reseal=False,
            second_open_fail=True,
        )
        strong_snapshot = self.engine.update(self.seed, strong_market, SignalState.TRIGGERED)
        fail_snapshot = self.engine.update(
            self.seed,
            fail_market,
            SignalState.DEFENSE,
            previous_snapshot=strong_snapshot,
        )

        self.assertLess(fail_snapshot.total_score, strong_snapshot.total_score)
        self.assertGreater(fail_snapshot.penalty_breakdown["SECOND_OPEN_FAIL"], 0.0)
        self.assertIn("SECOND_OPEN_FAIL_ACTIVE", fail_snapshot.reason_codes)
        self.assertTrue(any("penalty:SECOND_OPEN_FAIL" in item for item in fail_snapshot.delta_explanation))


if __name__ == "__main__":
    unittest.main()
