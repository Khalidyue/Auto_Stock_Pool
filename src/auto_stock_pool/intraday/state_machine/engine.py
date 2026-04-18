from __future__ import annotations

from auto_stock_pool.config.schema import IntradayStateMachineConfig
from auto_stock_pool.intraday.models import MarketState, ScoreSnapshot, SessionSeedRecord, SignalState, SignalTransition


class SignalStateMachine:
    def __init__(self, config: IntradayStateMachineConfig) -> None:
        self.config = config

    def on_event(
        self,
        *,
        previous_state: SignalState,
        market_state: MarketState,
        seed_profile: SessionSeedRecord,
        score_snapshot: ScoreSnapshot,
    ) -> SignalTransition:
        next_state = self._decide_state(previous_state, market_state, score_snapshot)
        reason_codes = self._reason_codes(previous_state, next_state, market_state, score_snapshot)
        explanation = (
            f"{previous_state.value}->{next_state.value} total={score_snapshot.total_score:.2f} "
            f"price_change={market_state.price_change_pct:.2f}% pullback={market_state.pullback_from_high_pct:.2f}%"
        )
        return SignalTransition(
            symbol=seed_profile.symbol,
            event_time=market_state.event_time,
            from_state=previous_state,
            to_state=next_state,
            changed=next_state != previous_state,
            reason_codes=reason_codes,
            explanation=explanation,
            source_refs=list(market_state.source_refs),
        )

    def _decide_state(
        self,
        previous_state: SignalState,
        market_state: MarketState,
        score_snapshot: ScoreSnapshot,
    ) -> SignalState:
        if market_state.is_suspended or market_state.is_stale:
            return SignalState.INVALIDATED
        if score_snapshot.total_score < self.config.invalidate_score_below:
            return SignalState.INVALIDATED
        if (
            previous_state in {SignalState.TRIGGERED, SignalState.DEFENSE}
            and market_state.pullback_from_high_pct >= self.config.defense_pullback_pct
        ):
            return SignalState.DEFENSE
        if market_state.breakout_confirmed and score_snapshot.total_score >= self.config.trigger_score_min:
            return SignalState.TRIGGERED
        if score_snapshot.total_score >= self.config.armed_score_min:
            return SignalState.ARMED
        if score_snapshot.total_score >= self.config.watch_score_min:
            return SignalState.WATCH
        return SignalState.IDLE

    def _reason_codes(
        self,
        previous_state: SignalState,
        next_state: SignalState,
        market_state: MarketState,
        score_snapshot: ScoreSnapshot,
    ) -> list[str]:
        reason_codes: list[str] = []
        if market_state.is_suspended:
            reason_codes.append("SESSION_SUSPENDED")
        if market_state.is_stale:
            reason_codes.append("INTRADAY_EVENT_STALE")
        if score_snapshot.total_score < self.config.invalidate_score_below:
            reason_codes.append("SCORE_BELOW_INVALIDATE_THRESHOLD")
        if next_state == SignalState.TRIGGERED:
            reason_codes.append("BREAKOUT_CONFIRMED")
        if next_state == SignalState.DEFENSE:
            reason_codes.append("DEFENSE_PULLBACK_TRIGGERED")
        if next_state == SignalState.WATCH:
            reason_codes.append("WATCH_THRESHOLD_MET")
        if next_state == SignalState.ARMED:
            reason_codes.append("ARMED_THRESHOLD_MET")
        if next_state == previous_state:
            reason_codes.append("STATE_STABLE")
        return reason_codes
