from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from ..schema import AppConfig
from ..models import (
    ActionRecommendation,
    AlertDecision,
    AlertTier,
    AlertType,
    DecisionEvidence,
    DecisionOutputBundle,
    DecisionTrace,
    EventEnvelope,
    MarketState,
    RecommendationType,
    RecommendationUrgency,
    ScoreSnapshot,
    SessionSeedRecord,
    SignalState,
    SignalTransition,
)
from auto_stock_pool.providers.health import ProviderHealthState


ENTRY_ALERT_TYPES = {AlertType.WATCH_ALERT, AlertType.TRIGGER_ALERT}
PROTECTIVE_ALERT_TYPES = {AlertType.DEFENSE_ALERT}
ENTRY_RECOMMENDATION_TYPES = {
    RecommendationType.CONTINUE_WATCH,
    RecommendationType.NEAR_TRIGGER_PREPARE,
    RecommendationType.TRIGGER_CONFIRM_ATTENTION,
}
PROTECTIVE_RECOMMENDATION_TYPES = {
    RecommendationType.DEFENSE_REDUCE_ATTENTION,
    RecommendationType.INVALIDATION_EXIT_REVIEW,
}
RISK_WORSEN_CODES = {
    "SECOND_OPEN_FAIL_ACTIVE",
    "PULLBACK_PRESSURE",
    "DEFENSE_STATE_ACTIVE",
    "INVALIDATED_STATE_ACTIVE",
    "DEFENSE_PULLBACK_TRIGGERED",
    "SCORE_BELOW_INVALIDATE_THRESHOLD",
}
SOURCE_ISSUE_STATES = {
    ProviderHealthState.DEGRADED.value,
    ProviderHealthState.STALE.value,
    ProviderHealthState.CONFLICTING.value,
    ProviderHealthState.UNAVAILABLE.value,
    "fail_closed",
}
STATE_RANK = {
    SignalState.IDLE: 0,
    SignalState.WATCH: 1,
    SignalState.ARMED: 2,
    SignalState.TRIGGERED: 3,
    SignalState.DEFENSE: 4,
    SignalState.INVALIDATED: 5,
}
OPERATOR_BLOCKING_ACTIONS = {"suppress_alert", "close_alert"}
OPERATOR_REOPEN_ACTION = "reopen_alert"


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass(slots=True)
class _RecommendationCandidate:
    recommendation_type: RecommendationType
    prerequisites: list[str]
    invalidation_conditions: list[str]
    operator_explanation: str


class DecisionOutputEngine:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._last_emitted_alerts: dict[tuple[str, str], AlertDecision] = {}
        self._last_published_recommendations: dict[tuple[str, str], ActionRecommendation] = {}
        self._operator_actions: list[dict[str, Any]] = []

    def reset(self, operator_actions: list[dict[str, Any]] | None = None) -> None:
        self._last_emitted_alerts.clear()
        self._last_published_recommendations.clear()
        self._operator_actions = sorted(
            list(operator_actions or []),
            key=lambda item: str(item.get("action_ts", "")),
        )

    def evaluate(
        self,
        *,
        trade_date: str,
        event: EventEnvelope,
        seed_profile: SessionSeedRecord,
        market_state: MarketState,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
        provider_context: dict[str, Any],
        provider_overview: dict[str, Any],
    ) -> DecisionOutputBundle:
        alert_type = self._candidate_alert_type(transition.to_state)
        alert_tier = self._alert_tier(alert_type)
        alert_key = self._alert_key(event.symbol, event.event_time, alert_tier.value)
        operator_context = self._operator_context(symbol=event.symbol, alert_tier=alert_tier.value)
        evidence = self._build_evidence(
            trade_date=trade_date,
            event=event,
            score_snapshot=score_snapshot,
            transition=transition,
            provider_context=provider_context,
            provider_overview=provider_overview,
            operator_context=operator_context,
        )

        previous_alert = self._last_emitted_alerts.get((event.symbol, alert_type.value))
        evidence_strength_delta = round(
            score_snapshot.total_score
            - (previous_alert.score_total if previous_alert else (score_snapshot.previous_total_score or 0.0)),
            4,
        )
        escalation_decision = self._escalation_decision(
            alert_type=alert_type,
            previous_alert=previous_alert,
            transition=transition,
            score_snapshot=score_snapshot,
            evidence_strength_delta=evidence_strength_delta,
        )
        cooldown_decision = self._cooldown_decision(
            symbol=event.symbol,
            alert_type=alert_type,
            event_time=event.event_time,
            previous_alert=previous_alert,
        )
        dedupe_decision = self._dedupe_decision(
            previous_alert=previous_alert,
            transition=transition,
            escalation_decision=escalation_decision,
        )
        suppression_decision = self._alert_suppression_decision(
            alert_type=alert_type,
            transition=transition,
            score_snapshot=score_snapshot,
            provider_context=provider_context,
            cooldown_decision=cooldown_decision,
            dedupe_decision=dedupe_decision,
            operator_context=operator_context,
            escalation_decision=escalation_decision,
        )
        should_emit = self._candidate_alert_exists(alert_type, transition, score_snapshot) and not suppression_decision["suppressed"]
        reason_codes = sorted(
            set(
                score_snapshot.reason_codes
                + transition.reason_codes
                + list(provider_context.get("reason_codes", []))
                + list(operator_context.get("reason_codes", []))
                + list(suppression_decision.get("reason_codes", []))
            )
        )
        source_refs = sorted(
            set(event.source_refs + seed_profile.seed_source_refs + list(operator_context.get("source_refs", [])))
        )
        message = self._alert_message(
            alert_type=alert_type,
            event=event,
            transition=transition,
            score_snapshot=score_snapshot,
            reason_codes=reason_codes,
            suppression_decision=suppression_decision,
        )
        alert = AlertDecision(
            alert_key=alert_key,
            event_id=event.event_id,
            alert_type=alert_type,
            alert_tier=alert_tier,
            symbol=event.symbol,
            event_time=event.event_time,
            signal_state=transition.to_state,
            should_emit=should_emit,
            cooldown_active=bool(cooldown_decision["active"]),
            message=message,
            reason_codes=reason_codes,
            source_refs=source_refs,
            score_total=score_snapshot.total_score,
            score_snapshot=score_snapshot.to_dict(),
            cooldown_decision=cooldown_decision,
            suppression_decision=suppression_decision,
            escalation_decision=escalation_decision,
            evidence=evidence,
        )

        recommendation_candidate = self._candidate_recommendation(
            signal_state=transition.to_state,
            market_state=market_state,
            score_snapshot=score_snapshot,
        )
        recommendation = None
        if recommendation_candidate is not None:
            recommendation = self._build_recommendation(
                candidate=recommendation_candidate,
                event=event,
                transition=transition,
                score_snapshot=score_snapshot,
                provider_context=provider_context,
                operator_context=operator_context,
                alert=alert,
                evidence=evidence,
            )
            if recommendation.should_publish:
                self._last_published_recommendations[(event.symbol, recommendation.recommendation_type.value)] = recommendation

        trace_reason_codes = sorted(
            set(reason_codes + list(recommendation.reason_codes if recommendation else []))
        )
        decision_trace = DecisionTrace(
            symbol=event.symbol,
            event_id=event.event_id,
            event_time=event.event_time,
            candidate_alert_type=alert_type.value,
            candidate_recommendation_type=(
                recommendation_candidate.recommendation_type.value if recommendation_candidate else RecommendationType.NONE.value
            ),
            evidence_strength_delta=evidence_strength_delta,
            cooldown_decision=cooldown_decision,
            dedupe_decision=dedupe_decision,
            suppression_decision=suppression_decision,
            escalation_decision=escalation_decision,
            final_output_state={
                "alert_emitted": should_emit,
                "alert_suppressed": not should_emit,
                "recommendation_published": bool(recommendation and recommendation.should_publish),
                "recommendation_suppressed": bool(recommendation and not recommendation.should_publish),
                "alert_type": alert_type.value,
                "recommendation_type": (
                    recommendation.recommendation_type.value if recommendation else RecommendationType.NONE.value
                ),
            },
            reason_codes=trace_reason_codes,
            source_refs=source_refs,
        )

        if should_emit:
            self._last_emitted_alerts[(event.symbol, alert_type.value)] = alert
        return DecisionOutputBundle(
            alert_decision=alert,
            action_recommendation=recommendation,
            decision_trace=decision_trace,
        )

    def _candidate_alert_type(self, signal_state: SignalState) -> AlertType:
        if signal_state in {SignalState.WATCH, SignalState.ARMED}:
            return AlertType.WATCH_ALERT
        if signal_state == SignalState.TRIGGERED:
            return AlertType.TRIGGER_ALERT
        if signal_state in {SignalState.DEFENSE, SignalState.INVALIDATED}:
            return AlertType.DEFENSE_ALERT
        return AlertType.INFO_ALERT

    def _alert_tier(self, alert_type: AlertType) -> AlertTier:
        if alert_type == AlertType.TRIGGER_ALERT:
            return AlertTier.TRIGGER
        if alert_type == AlertType.DEFENSE_ALERT:
            return AlertTier.DEFENSE
        if alert_type == AlertType.WATCH_ALERT:
            return AlertTier.WATCH
        return AlertTier.INFO

    def _candidate_alert_exists(
        self,
        alert_type: AlertType,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
    ) -> bool:
        if alert_type == AlertType.INFO_ALERT:
            return False
        if alert_type == AlertType.WATCH_ALERT:
            return score_snapshot.total_score >= self.config.intraday.alerts.watch_min_score
        if alert_type == AlertType.TRIGGER_ALERT:
            return score_snapshot.total_score >= self.config.intraday.alerts.trigger_min_score
        if alert_type == AlertType.DEFENSE_ALERT:
            return (
                transition.to_state in {SignalState.DEFENSE, SignalState.INVALIDATED}
                or score_snapshot.total_score >= self.config.intraday.alerts.defense_min_score
            )
        return False

    def _cooldown_decision(
        self,
        *,
        symbol: str,
        alert_type: AlertType,
        event_time: str,
        previous_alert: AlertDecision | None,
    ) -> dict[str, Any]:
        cooldown_map = self.config.intraday.alerts.cooldown_minutes_by_type
        window_minutes = int(cooldown_map.get(alert_type.value, self.config.intraday.alerts.cooldown_minutes))
        if previous_alert is None:
            return {
                "active": False,
                "window_minutes": window_minutes,
                "reason_code": "",
                "last_emitted_event_time": "",
            }
        delta = _parse_timestamp(event_time) - _parse_timestamp(previous_alert.event_time)
        active = delta < timedelta(minutes=window_minutes)
        return {
            "active": active,
            "window_minutes": window_minutes,
            "reason_code": "ALERT_COOLDOWN_ACTIVE" if active else "",
            "last_emitted_event_time": previous_alert.event_time,
        }

    def _escalation_decision(
        self,
        *,
        alert_type: AlertType,
        previous_alert: AlertDecision | None,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
        evidence_strength_delta: float,
    ) -> dict[str, Any]:
        previous_state = previous_alert.signal_state if previous_alert else transition.from_state
        state_upgrade = STATE_RANK[transition.to_state] > STATE_RANK[previous_state]
        risk_worsened = transition.to_state in {SignalState.DEFENSE, SignalState.INVALIDATED} and (
            transition.changed
            or score_snapshot.score_delta <= -self.config.intraday.alerts.escalation_min_score_delta
            or any(code in RISK_WORSEN_CODES for code in score_snapshot.reason_codes + transition.reason_codes)
        )
        evidence_strengthened = evidence_strength_delta >= self.config.intraday.alerts.evidence_strength_min_delta
        eligible = previous_alert is None or (
            (self.config.intraday.alerts.allow_emit_on_state_upgrade and state_upgrade)
            or (self.config.intraday.alerts.allow_emit_on_risk_worsen and risk_worsened)
            or evidence_strengthened
        )
        return {
            "eligible": eligible,
            "state_upgrade": state_upgrade,
            "risk_worsened": risk_worsened,
            "evidence_strengthened": evidence_strengthened,
            "reason_code": (
                "STATE_UPGRADE"
                if state_upgrade
                else "RISK_WORSENED"
                if risk_worsened
                else "EVIDENCE_STRENGTHENED"
                if evidence_strengthened
                else "NO_ESCALATION"
            ),
            "previous_alert_key": previous_alert.alert_key if previous_alert else "",
        }

    def _dedupe_decision(
        self,
        *,
        previous_alert: AlertDecision | None,
        transition: SignalTransition,
        escalation_decision: dict[str, Any],
    ) -> dict[str, Any]:
        if previous_alert is None:
            return {
                "suppressed": False,
                "reason_code": "",
                "previous_alert_key": "",
            }
        suppressed = (
            previous_alert.signal_state == transition.to_state
            and not escalation_decision["eligible"]
        )
        return {
            "suppressed": suppressed,
            "reason_code": "ALERT_DEDUPE_SUPPRESSED" if suppressed else "",
            "previous_alert_key": previous_alert.alert_key,
        }

    def _alert_suppression_decision(
        self,
        *,
        alert_type: AlertType,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
        provider_context: dict[str, Any],
        cooldown_decision: dict[str, Any],
        dedupe_decision: dict[str, Any],
        operator_context: dict[str, Any],
        escalation_decision: dict[str, Any],
    ) -> dict[str, Any]:
        if alert_type == AlertType.INFO_ALERT:
            return {
                "suppressed": True,
                "category": "no_candidate",
                "reason_codes": ["NO_ALERT_CANDIDATE"],
                "explanation": "Signal state does not produce an outward-facing alert.",
            }
        if "INTRADAY_EVENT_STALE" in transition.reason_codes or "SESSION_SUSPENDED" in transition.reason_codes:
            return {
                "suppressed": True,
                "category": "event_integrity",
                "reason_codes": sorted(
                    set(code for code in transition.reason_codes if code in {"INTRADAY_EVENT_STALE", "SESSION_SUSPENDED"})
                ),
                "explanation": "Event is stale or suspended, so outward-facing alert publication is blocked.",
            }
        if cooldown_decision["active"]:
            return {
                "suppressed": True,
                "category": "cooldown",
                "reason_codes": ["ALERT_COOLDOWN_ACTIVE"],
                "explanation": "Same symbol and alert type is inside the configured cooldown window.",
            }
        if dedupe_decision["suppressed"]:
            return {
                "suppressed": True,
                "category": "dedupe",
                "reason_codes": ["ALERT_DEDUPE_SUPPRESSED"],
                "explanation": "No state upgrade, risk worsening, or material evidence increase since the last emitted alert.",
            }
        provider_state = str(provider_context.get("state", ProviderHealthState.HEALTHY.value))
        if provider_state in SOURCE_ISSUE_STATES:
            if alert_type in ENTRY_ALERT_TYPES and self.config.intraday.alerts.source_issue_entry_suppression_enabled:
                return {
                    "suppressed": True,
                    "category": "source_issue",
                    "reason_codes": ["SOURCE_HEALTH_SUPPRESSED"],
                    "explanation": "Entry-oriented alert is suppressed because source health is degraded.",
                }
            if alert_type in PROTECTIVE_ALERT_TYPES and not self.config.intraday.alerts.source_issue_defense_allow_publish:
                return {
                    "suppressed": True,
                    "category": "source_issue",
                    "reason_codes": ["SOURCE_HEALTH_SUPPRESSED"],
                    "explanation": "Protective alert publishing is disabled under degraded source health.",
                }
        if operator_context["blocks_same_type"]:
            return {
                "suppressed": True,
                "category": "operator",
                "reason_codes": [operator_context["blocking_reason_code"]],
                "explanation": "Operator lifecycle currently blocks this alert type until reopen or a stronger state transition.",
            }
        if (
            transition.to_state == SignalState.WATCH
            and score_snapshot.total_score < self.config.intraday.alerts.watch_min_score
        ):
            return {
                "suppressed": True,
                "category": "threshold",
                "reason_codes": ["WATCH_SCORE_TOO_LOW"],
                "explanation": "Watch alert threshold is not met.",
            }
        return {
            "suppressed": False,
            "category": "none",
            "reason_codes": [],
            "explanation": "Alert is publishable.",
        }

    def _candidate_recommendation(
        self,
        *,
        signal_state: SignalState,
        market_state: MarketState,
        score_snapshot: ScoreSnapshot,
    ) -> _RecommendationCandidate | None:
        if signal_state == SignalState.WATCH:
            return _RecommendationCandidate(
                recommendation_type=RecommendationType.CONTINUE_WATCH,
                prerequisites=["state=WATCH", f"score>={self.config.intraday.recommendations.entry_min_score:.2f}"],
                invalidation_conditions=["state=DEFENSE", "state=INVALIDATED", "source_health_conflict"],
                operator_explanation="Watch setup is valid. Continue monitoring confirmation quality and liquidity support.",
            )
        if signal_state == SignalState.ARMED:
            return _RecommendationCandidate(
                recommendation_type=RecommendationType.NEAR_TRIGGER_PREPARE,
                prerequisites=["state=ARMED", "breakout not fully confirmed"],
                invalidation_conditions=["state=DEFENSE", "state=INVALIDATED", "score deterioration"],
                operator_explanation="Near trigger. Prepare attention and confirm breakout on fresh minute evidence.",
            )
        if signal_state == SignalState.TRIGGERED:
            return _RecommendationCandidate(
                recommendation_type=RecommendationType.TRIGGER_CONFIRM_ATTENTION,
                prerequisites=["state=TRIGGERED", "breakout_confirmed", f"score>={self.config.intraday.recommendations.trigger_min_score:.2f}"],
                invalidation_conditions=["state=DEFENSE", "state=INVALIDATED", "breakout failure on new event"],
                operator_explanation="Trigger confirmed. Treat as paper-only attention item and verify continuation quality.",
            )
        if signal_state == SignalState.DEFENSE:
            return _RecommendationCandidate(
                recommendation_type=RecommendationType.DEFENSE_REDUCE_ATTENTION,
                prerequisites=["state=DEFENSE", f"pullback>={market_state.pullback_from_high_pct:.2f}%"],
                invalidation_conditions=["fresh trigger confirmation on new event"],
                operator_explanation="Defense state active. Reduce attention, tighten review, and avoid aggressive follow-through assumptions.",
            )
        if signal_state == SignalState.INVALIDATED:
            return _RecommendationCandidate(
                recommendation_type=RecommendationType.INVALIDATION_EXIT_REVIEW,
                prerequisites=["state=INVALIDATED", "live trust degraded or setup invalidated"],
                invalidation_conditions=["new valid event rebuilds WATCH state"],
                operator_explanation="Setup invalidated. Move to exit/review workflow and wait for a fresh rebuild.",
            )
        return None

    def _build_recommendation(
        self,
        *,
        candidate: _RecommendationCandidate,
        event: EventEnvelope,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
        provider_context: dict[str, Any],
        operator_context: dict[str, Any],
        alert: AlertDecision,
        evidence: DecisionEvidence,
    ) -> ActionRecommendation:
        recommendation_key = f"{event.symbol}|{event.event_time}|{candidate.recommendation_type.value}"
        suppression_decision = self._recommendation_suppression_decision(
            candidate=candidate,
            provider_context=provider_context,
            operator_context=operator_context,
            alert=alert,
        )
        confidence = self._recommendation_confidence(score_snapshot, provider_context)
        urgency = self._recommendation_urgency(transition.to_state)
        reason_codes = sorted(
            set(alert.reason_codes + list(suppression_decision.get("reason_codes", [])))
        )
        should_publish = not suppression_decision["suppressed"] and self._recommendation_should_publish(
            symbol=event.symbol,
            candidate=candidate,
            transition=transition,
            alert=alert,
        )
        return ActionRecommendation(
            recommendation_key=recommendation_key,
            recommendation_type=candidate.recommendation_type,
            symbol=event.symbol,
            event_id=event.event_id,
            event_time=event.event_time,
            signal_state=transition.to_state,
            prerequisites=list(candidate.prerequisites),
            invalidation_conditions=list(candidate.invalidation_conditions),
            confidence=confidence,
            urgency=urgency,
            reason_codes=reason_codes,
            source_refs=list(alert.source_refs),
            score_snapshot=score_snapshot.to_dict(),
            operator_explanation=candidate.operator_explanation,
            should_publish=should_publish,
            suppression_decision=suppression_decision,
            disclaimer=self.config.intraday.recommendations.disclaimer,
            evidence=evidence,
        )

    def _recommendation_should_publish(
        self,
        *,
        symbol: str,
        candidate: _RecommendationCandidate,
        transition: SignalTransition,
        alert: AlertDecision,
    ) -> bool:
        previous = self._last_published_recommendations.get((symbol, candidate.recommendation_type.value))
        if previous is None:
            return True and not alert.suppression_decision["suppressed"]
        if transition.changed:
            return True and not alert.suppression_decision["suppressed"]
        return alert.should_emit

    def _recommendation_confidence(
        self,
        score_snapshot: ScoreSnapshot,
        provider_context: dict[str, Any],
    ) -> float:
        confidence = max(0.0, min(1.0, score_snapshot.total_score / max(self.config.intraday.scoring.clamp_max, 1.0)))
        provider_state = str(provider_context.get("state", ProviderHealthState.HEALTHY.value))
        if provider_state == ProviderHealthState.DEGRADED.value:
            confidence -= self.config.intraday.recommendations.source_issue_confidence_penalty
        elif provider_state == ProviderHealthState.STALE.value:
            confidence -= self.config.intraday.recommendations.stale_confidence_penalty
        elif provider_state in {ProviderHealthState.CONFLICTING.value, ProviderHealthState.UNAVAILABLE.value, "fail_closed"}:
            confidence -= self.config.intraday.recommendations.conflict_confidence_penalty
        return round(max(0.0, min(1.0, confidence)), 4)

    def _recommendation_urgency(self, signal_state: SignalState) -> RecommendationUrgency:
        if signal_state in {SignalState.DEFENSE, SignalState.INVALIDATED}:
            return RecommendationUrgency.CRITICAL
        if signal_state == SignalState.TRIGGERED:
            return RecommendationUrgency.HIGH
        if signal_state == SignalState.ARMED:
            return RecommendationUrgency.MEDIUM
        return RecommendationUrgency.LOW

    def _recommendation_suppression_decision(
        self,
        *,
        candidate: _RecommendationCandidate,
        provider_context: dict[str, Any],
        operator_context: dict[str, Any],
        alert: AlertDecision,
    ) -> dict[str, Any]:
        provider_state = str(provider_context.get("state", ProviderHealthState.HEALTHY.value))
        if candidate.recommendation_type in ENTRY_RECOMMENDATION_TYPES and alert.suppression_decision["suppressed"]:
            return {
                "suppressed": True,
                "reason_codes": sorted(set(alert.suppression_decision.get("reason_codes", []))),
                "explanation": "Entry-oriented recommendation cannot bypass a suppressed alert decision.",
            }
        if alert.suppression_decision["suppressed"] and any(
            code in {"INTRADAY_EVENT_STALE", "SESSION_SUSPENDED"}
            for code in alert.suppression_decision.get("reason_codes", [])
        ):
            return {
                "suppressed": True,
                "reason_codes": sorted(set(alert.suppression_decision.get("reason_codes", []))),
                "explanation": "Recommendation is suppressed because the underlying event is stale or suspended.",
            }
        if candidate.recommendation_type in ENTRY_RECOMMENDATION_TYPES and provider_state in SOURCE_ISSUE_STATES:
            return {
                "suppressed": True,
                "reason_codes": ["SOURCE_HEALTH_SUPPRESSED"],
                "explanation": "Entry-oriented recommendation is suppressed under degraded source health.",
            }
        if (
            candidate.recommendation_type in PROTECTIVE_RECOMMENDATION_TYPES
            and provider_state in SOURCE_ISSUE_STATES
            and not self.config.intraday.recommendations.protective_publish_on_source_issue
        ):
            return {
                "suppressed": True,
                "reason_codes": ["SOURCE_HEALTH_SUPPRESSED"],
                "explanation": "Protective recommendation publishing is disabled under degraded source health.",
            }
        if operator_context["blocks_same_type"]:
            return {
                "suppressed": True,
                "reason_codes": [operator_context["blocking_reason_code"]],
                "explanation": "Operator lifecycle currently blocks publishing a same-type outward output.",
            }
        return {
            "suppressed": False,
            "reason_codes": [],
            "explanation": "Recommendation is publishable.",
        }

    def _build_evidence(
        self,
        *,
        trade_date: str,
        event: EventEnvelope,
        score_snapshot: ScoreSnapshot,
        transition: SignalTransition,
        provider_context: dict[str, Any],
        provider_overview: dict[str, Any],
        operator_context: dict[str, Any],
    ) -> DecisionEvidence:
        return DecisionEvidence(
            trade_date=trade_date,
            event_id=event.event_id,
            event_time=event.event_time,
            symbol=event.symbol,
            reason_codes=sorted(
                set(score_snapshot.reason_codes + transition.reason_codes + list(provider_context.get("reason_codes", [])))
            ),
            source_refs=sorted(set(event.source_refs + transition.source_refs)),
            score_snapshot=score_snapshot.to_dict(),
            signal_transition=transition.to_dict(),
            provider_context={
                "symbol_state": dict(provider_context),
                "overview": dict(provider_overview),
            },
            operator_context=dict(operator_context),
        )

    def _alert_message(
        self,
        *,
        alert_type: AlertType,
        event: EventEnvelope,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
        reason_codes: list[str],
        suppression_decision: dict[str, Any],
    ) -> str:
        headline = {
            AlertType.WATCH_ALERT: "watch setup",
            AlertType.TRIGGER_ALERT: "trigger confirmed",
            AlertType.DEFENSE_ALERT: "defense / invalidation",
            AlertType.INFO_ALERT: "no outward alert",
        }[alert_type]
        evidence_preview = ", ".join(reason_codes[:3]) if reason_codes else "no_reason_codes"
        if suppression_decision["suppressed"]:
            return (
                f"{event.symbol} {headline} suppressed at {score_snapshot.total_score:.2f} "
                f"({suppression_decision['category']}; {evidence_preview})"
            )
        return (
            f"{event.symbol} {headline}: state={transition.to_state.value} "
            f"score={score_snapshot.total_score:.2f} evidence={evidence_preview}"
        )

    def _operator_context(self, *, symbol: str, alert_tier: str) -> dict[str, Any]:
        relevant = [
            action
            for action in self._operator_actions
            if str(action.get("symbol")) == symbol and str(action.get("alert_tier")) == alert_tier
        ]
        latest_action = relevant[-1] if relevant else {}
        latest_action_type = str(latest_action.get("action_type", ""))
        blocks_same_type = latest_action_type in OPERATOR_BLOCKING_ACTIONS
        if blocks_same_type:
            for action in reversed(relevant):
                action_type = str(action.get("action_type", ""))
                if action_type == OPERATOR_REOPEN_ACTION:
                    blocks_same_type = False
                    break
                if action_type in OPERATOR_BLOCKING_ACTIONS:
                    blocks_same_type = True
                    latest_action = action
                    latest_action_type = action_type
                    break
        return {
            "latest_action_type": latest_action_type,
            "reason_codes": list(latest_action.get("reason_codes", [])),
            "source_refs": list(latest_action.get("source_refs", [])),
            "action_ts": str(latest_action.get("action_ts", "")),
            "blocks_same_type": blocks_same_type and self.config.intraday.alerts.operator_suppression_blocks_same_type,
            "blocking_reason_code": (
                "OPERATOR_ALERT_SUPPRESSION_ACTIVE"
                if latest_action_type == "suppress_alert"
                else "OPERATOR_ALERT_CLOSED"
                if latest_action_type == "close_alert"
                else ""
            ),
        }

    def _alert_key(self, symbol: str, event_time: str, alert_tier: str) -> str:
        return f"{symbol}|{event_time}|{alert_tier}"
