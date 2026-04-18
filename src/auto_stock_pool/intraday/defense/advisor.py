from __future__ import annotations

from auto_stock_pool.intraday.models import (
    DefenseRecommendation,
    RecommendationType,
    RecommendationUrgency,
    MarketState,
    ScoreSnapshot,
    SessionSeedRecord,
    SignalState,
)


class DefenseAdvisor:
    def evaluate(
        self,
        *,
        score_snapshot: ScoreSnapshot,
        signal_state: SignalState,
        market_state: MarketState,
        seed_profile: SessionSeedRecord,
    ) -> DefenseRecommendation | None:
        if signal_state == SignalState.TRIGGERED:
            return DefenseRecommendation(
                recommendation_key=f"{seed_profile.symbol}|{market_state.event_time}|trigger_confirm_attention",
                recommendation_type=RecommendationType.TRIGGER_CONFIRM_ATTENTION,
                symbol=seed_profile.symbol,
                event_id="legacy_defense_advisor",
                event_time=market_state.event_time,
                signal_state=signal_state,
                prerequisites=["state=TRIGGERED", "score_above_trigger_threshold", "breakout_confirmed"],
                invalidation_conditions=["state=DEFENSE", "state=INVALIDATED"],
                confidence=round(score_snapshot.total_score / 100.0, 4),
                urgency=RecommendationUrgency.HIGH,
                reason_codes=list(score_snapshot.reason_codes),
                source_refs=list(market_state.source_refs),
                score_snapshot=score_snapshot.to_dict(),
                operator_explanation="Trigger confirmed. Track continuation and prepare paper execution only.",
            )
        if signal_state == SignalState.DEFENSE:
            return DefenseRecommendation(
                recommendation_key=f"{seed_profile.symbol}|{market_state.event_time}|defense_reduce_attention",
                recommendation_type=RecommendationType.DEFENSE_REDUCE_ATTENTION,
                symbol=seed_profile.symbol,
                event_id="legacy_defense_advisor",
                event_time=market_state.event_time,
                signal_state=signal_state,
                prerequisites=["state=DEFENSE", "review pullback and liquidity deterioration"],
                invalidation_conditions=["new trigger confirmation on fresh data"],
                confidence=round(score_snapshot.total_score / 100.0, 4),
                urgency=RecommendationUrgency.CRITICAL,
                reason_codes=list(score_snapshot.reason_codes),
                source_refs=list(market_state.source_refs),
                score_snapshot=score_snapshot.to_dict(),
                operator_explanation="Pullback from the session high hit the defense threshold.",
            )
        if signal_state == SignalState.ARMED:
            return DefenseRecommendation(
                recommendation_key=f"{seed_profile.symbol}|{market_state.event_time}|near_trigger_prepare",
                recommendation_type=RecommendationType.NEAR_TRIGGER_PREPARE,
                symbol=seed_profile.symbol,
                event_id="legacy_defense_advisor",
                event_time=market_state.event_time,
                signal_state=signal_state,
                prerequisites=["state=ARMED", "no breakout yet"],
                invalidation_conditions=["state=INVALIDATED", "liquidity weakens materially"],
                confidence=round(score_snapshot.total_score / 100.0, 4),
                urgency=RecommendationUrgency.MEDIUM,
                reason_codes=list(score_snapshot.reason_codes),
                source_refs=list(market_state.source_refs),
                score_snapshot=score_snapshot.to_dict(),
                operator_explanation="Armed state reached. Wait for confirmation instead of acting early.",
            )
        return None
