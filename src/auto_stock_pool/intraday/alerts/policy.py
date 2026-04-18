from __future__ import annotations

from datetime import datetime, timedelta

from ..schema import IntradayAlertConfig
from ..models import AlertDecision, AlertTier, ScoreSnapshot, SignalState, SignalTransition


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class AlertPolicyEngine:
    def __init__(self, config: IntradayAlertConfig) -> None:
        self.config = config
        self._last_emitted: dict[tuple[str, str], datetime] = {}

    def evaluate(
        self,
        *,
        symbol: str,
        event_time: str,
        score_snapshot: ScoreSnapshot,
        previous_state: SignalState,
        transition: SignalTransition,
        source_refs: list[str],
    ) -> AlertDecision:
        tier = self._tier_for_transition(transition.to_state)
        should_emit = self._should_emit(tier, score_snapshot, previous_state, transition)
        cooldown_active = False
        if should_emit:
            key = (symbol, tier.value)
            last_emitted = self._last_emitted.get(key)
            now = _parse_timestamp(event_time)
            if last_emitted and now - last_emitted < timedelta(minutes=self.config.cooldown_minutes):
                cooldown_active = True
                should_emit = False
            else:
                self._last_emitted[key] = now
        message = self._message(tier, transition, score_snapshot)
        reason_codes = list(transition.reason_codes)
        if cooldown_active:
            reason_codes.append("ALERT_COOLDOWN_ACTIVE")
        return AlertDecision(
            symbol=symbol,
            event_time=event_time,
            alert_tier=tier,
            should_emit=should_emit,
            cooldown_active=cooldown_active,
            message=message,
            reason_codes=reason_codes,
            source_refs=list(source_refs),
            score_total=score_snapshot.total_score,
        )

    def _tier_for_transition(self, signal_state: SignalState) -> AlertTier:
        if signal_state == SignalState.TRIGGERED:
            return AlertTier.TRIGGER
        if signal_state == SignalState.DEFENSE:
            return AlertTier.DEFENSE
        if signal_state in {SignalState.WATCH, SignalState.ARMED}:
            return AlertTier.WATCH
        return AlertTier.INFO

    def _should_emit(
        self,
        tier: AlertTier,
        score_snapshot: ScoreSnapshot,
        previous_state: SignalState,
        transition: SignalTransition,
    ) -> bool:
        if tier == AlertTier.INFO:
            return False
        if transition.changed and tier in {AlertTier.TRIGGER, AlertTier.DEFENSE}:
            return True
        if tier == AlertTier.WATCH and transition.to_state in {SignalState.WATCH, SignalState.ARMED}:
            return transition.changed and score_snapshot.total_score >= self.config.watch_min_score
        if tier == AlertTier.TRIGGER:
            return score_snapshot.total_score >= self.config.trigger_min_score
        if tier == AlertTier.DEFENSE:
            return score_snapshot.total_score >= self.config.defense_min_score or transition.changed
        return previous_state != transition.to_state

    def _message(self, tier: AlertTier, transition: SignalTransition, score_snapshot: ScoreSnapshot) -> str:
        if tier == AlertTier.TRIGGER:
            return f"{transition.symbol} entered TRIGGERED at {score_snapshot.total_score:.2f}"
        if tier == AlertTier.DEFENSE:
            return f"{transition.symbol} entered DEFENSE at {score_snapshot.total_score:.2f}"
        if tier == AlertTier.WATCH:
            return f"{transition.symbol} entered {transition.to_state.value} at {score_snapshot.total_score:.2f}"
        return f"{transition.symbol} remains {transition.to_state.value}"
