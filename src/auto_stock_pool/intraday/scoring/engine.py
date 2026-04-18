from __future__ import annotations

from auto_stock_pool.config.schema import AppConfig, IntradayScoringConfig
from auto_stock_pool.intraday.models import MarketState, ScoreSnapshot, SessionSeedRecord, SignalState


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _normalize(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.0
    return _clamp((value - low) / (high - low), 0.0, 1.0)


class CompositeScoreEngine:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.weights: IntradayScoringConfig = config.intraday.scoring

    def update(
        self,
        seed_profile: SessionSeedRecord,
        market_state: MarketState,
        signal_state: SignalState,
        previous_snapshot: ScoreSnapshot | None = None,
    ) -> ScoreSnapshot:
        static_breakdown = self._static_breakdown(seed_profile)
        dynamic_breakdown = self._dynamic_breakdown(market_state)
        penalty_breakdown = self._penalty_breakdown(market_state, signal_state)

        static_total = sum(static_breakdown.values())
        dynamic_total = sum(dynamic_breakdown.values())
        penalty_total = sum(penalty_breakdown.values())
        unclamped_total = static_total + dynamic_total - penalty_total
        total_score = _clamp(unclamped_total, self.weights.clamp_min, self.weights.clamp_max)

        reason_codes = self._reason_codes(market_state, signal_state, dynamic_breakdown, penalty_breakdown)
        previous_total = previous_snapshot.total_score if previous_snapshot else None
        score_delta = round(total_score - previous_total, 4) if previous_total is not None else round(total_score, 4)
        delta_explanation = self._delta_explanation(
            previous_snapshot=previous_snapshot,
            static_breakdown=static_breakdown,
            dynamic_breakdown=dynamic_breakdown,
            penalty_breakdown=penalty_breakdown,
            total_score=total_score,
        )

        static_breakdown = {key: round(value, 4) for key, value in static_breakdown.items()}
        dynamic_breakdown = {key: round(value, 4) for key, value in dynamic_breakdown.items()}
        penalty_breakdown = {key: round(value, 4) for key, value in penalty_breakdown.items()}

        component_scores = {
            "static_total": round(static_total, 4),
            "dynamic_total": round(dynamic_total, 4),
            "penalty_total": round(penalty_total, 4),
            **{f"static:{key}": value for key, value in static_breakdown.items()},
            **{f"dynamic:{key}": value for key, value in dynamic_breakdown.items()},
            **{f"penalty:{key}": value for key, value in penalty_breakdown.items()},
        }
        return ScoreSnapshot(
            symbol=seed_profile.symbol,
            event_time=market_state.event_time,
            total_score=round(total_score, 4),
            previous_total_score=round(previous_total, 4) if previous_total is not None else None,
            score_delta=score_delta,
            static_component_breakdown=static_breakdown,
            dynamic_component_breakdown=dynamic_breakdown,
            penalty_breakdown=penalty_breakdown,
            component_scores=component_scores,
            threshold_snapshot={
                "watch": self.config.intraday.state_machine.watch_score_min,
                "armed": self.config.intraday.state_machine.armed_score_min,
                "trigger": self.config.intraday.state_machine.trigger_score_min,
                "invalidate": self.config.intraday.state_machine.invalidate_score_below,
                "vwap_hold_min_pct": self.weights.vwap_hold_min_pct,
                "local_break_min_pct": self.weights.local_break_min_pct,
                "vol_surge_min": self.weights.vol_surge_min,
                "turnover_ok_min": self.weights.turnover_ok_min,
                "turnover_ok_max": self.weights.turnover_ok_max,
            },
            reason_codes=reason_codes,
            delta_explanation=delta_explanation,
            source_refs=list(market_state.source_refs),
        )

    def _static_breakdown(self, seed_profile: SessionSeedRecord) -> dict[str, float]:
        tier_multiplier = self.weights.seed_tier_multipliers.get(seed_profile.seed_tier, 0.80)
        static_total = _clamp(seed_profile.static_score, 0.0, 100.0) * self.weights.static_weight * tier_multiplier
        raw_breakdown = {
            key: float(value)
            for key, value in seed_profile.static_score_breakdown.items()
            if key != "total"
        }
        if not raw_breakdown:
            return {"seed_base": static_total}
        normalizer = sum(max(value, 0.0) for value in raw_breakdown.values()) or 1.0
        return {
            key: static_total * (max(value, 0.0) / normalizer)
            for key, value in raw_breakdown.items()
        }

    def _dynamic_breakdown(self, market_state: MarketState) -> dict[str, float]:
        vwap_strength = _normalize(
            market_state.last_vs_vwap_pct,
            self.weights.vwap_hold_min_pct,
            self.weights.vwap_hold_full_pct,
        )
        local_break_strength = _normalize(
            market_state.local_break_distance_pct,
            self.weights.local_break_min_pct,
            self.weights.local_break_full_pct,
        ) if market_state.local_break_confirm else 0.0
        vol_surge_strength = _normalize(
            market_state.volume_ratio,
            self.weights.vol_surge_min,
            self.weights.vol_surge_full,
        )
        turnover_strength = 1.0 if market_state.turnover_ok else 0.0
        first_open_reseal_strength = 1.0 if market_state.first_open_reseal else 0.0

        return {
            "VWAP_HOLD": self.weights.vwap_hold_weight * vwap_strength if market_state.vwap_hold else 0.0,
            "LOCAL_BREAK_CONFIRM": self.weights.local_break_confirm_weight * local_break_strength,
            "VOL_SURGE": self.weights.vol_surge_weight * vol_surge_strength if market_state.vol_surge else 0.0,
            "TURNOVER_OK": self.weights.turnover_ok_weight * turnover_strength,
            "FIRST_OPEN_RESEAL": self.weights.first_open_reseal_weight * first_open_reseal_strength,
        }

    def _penalty_breakdown(self, market_state: MarketState, signal_state: SignalState) -> dict[str, float]:
        pullback_penalty = 0.0
        if market_state.pullback_from_high_pct >= self.weights.pullback_penalty_start_pct:
            pullback_penalty = self.weights.pullback_penalty_max * _normalize(
                market_state.pullback_from_high_pct,
                self.weights.pullback_penalty_start_pct,
                self.weights.pullback_penalty_full_pct,
            )
        return {
            "SECOND_OPEN_FAIL": self.weights.second_open_fail_penalty if market_state.second_open_fail else 0.0,
            "PULLBACK_PRESSURE": pullback_penalty,
            "DEFENSE_STATE": self.weights.defense_state_penalty if signal_state == SignalState.DEFENSE else 0.0,
            "INVALIDATED_STATE": self.weights.invalidated_state_penalty if signal_state == SignalState.INVALIDATED else 0.0,
            "STALE_INPUT": self.weights.stale_input_penalty if market_state.is_stale else 0.0,
        }

    def _reason_codes(
        self,
        market_state: MarketState,
        signal_state: SignalState,
        dynamic_breakdown: dict[str, float],
        penalty_breakdown: dict[str, float],
    ) -> list[str]:
        reason_codes: list[str] = []
        if dynamic_breakdown["VWAP_HOLD"] > 0:
            reason_codes.append("VWAP_HOLD_ACTIVE")
        if dynamic_breakdown["LOCAL_BREAK_CONFIRM"] > 0:
            reason_codes.append("LOCAL_BREAK_CONFIRM_ACTIVE")
        if dynamic_breakdown["VOL_SURGE"] > 0:
            reason_codes.append("VOL_SURGE_ACTIVE")
        if dynamic_breakdown["TURNOVER_OK"] > 0:
            reason_codes.append("TURNOVER_OK_ACTIVE")
        if dynamic_breakdown["FIRST_OPEN_RESEAL"] > 0:
            reason_codes.append("FIRST_OPEN_RESEAL_ACTIVE")
        if penalty_breakdown["SECOND_OPEN_FAIL"] > 0:
            reason_codes.append("SECOND_OPEN_FAIL_ACTIVE")
        if penalty_breakdown["PULLBACK_PRESSURE"] > 0:
            reason_codes.append("PULLBACK_PRESSURE")
        if penalty_breakdown["STALE_INPUT"] > 0:
            reason_codes.append("STALE_SCORE_INPUT")
        if market_state.vwap_proxy:
            reason_codes.append("VWAP_PROXY_IN_USE")
        if signal_state == SignalState.DEFENSE:
            reason_codes.append("DEFENSE_STATE_ACTIVE")
        if signal_state == SignalState.INVALIDATED:
            reason_codes.append("INVALIDATED_STATE_ACTIVE")
        return sorted(set(reason_codes))

    def _delta_explanation(
        self,
        *,
        previous_snapshot: ScoreSnapshot | None,
        static_breakdown: dict[str, float],
        dynamic_breakdown: dict[str, float],
        penalty_breakdown: dict[str, float],
        total_score: float,
    ) -> list[str]:
        if previous_snapshot is None:
            return [f"INITIAL_SCORE {total_score:.2f} from first intraday event"]
        explanations: list[str] = []
        current_flat = {
            **{f"static:{key}": value for key, value in static_breakdown.items()},
            **{f"dynamic:{key}": value for key, value in dynamic_breakdown.items()},
            **{f"penalty:{key}": -value for key, value in penalty_breakdown.items()},
        }
        previous_flat = {
            **{f"static:{key}": value for key, value in previous_snapshot.static_component_breakdown.items()},
            **{f"dynamic:{key}": value for key, value in previous_snapshot.dynamic_component_breakdown.items()},
            **{f"penalty:{key}": -value for key, value in previous_snapshot.penalty_breakdown.items()},
        }
        for key in sorted(set(current_flat) | set(previous_flat)):
            previous_value = previous_flat.get(key, 0.0)
            current_value = current_flat.get(key, 0.0)
            delta = current_value - previous_value
            if abs(delta) < 0.0001:
                continue
            explanations.append(f"{key} {'+' if delta >= 0 else ''}{delta:.2f}")
        score_delta = total_score - previous_snapshot.total_score
        explanations.append(
            f"TOTAL {'+' if score_delta >= 0 else ''}{score_delta:.2f} ({previous_snapshot.total_score:.2f}->{total_score:.2f})"
        )
        return explanations
