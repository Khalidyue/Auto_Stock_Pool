from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ProviderHealthState(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    CONFLICTING = "conflicting"
    STALE = "stale"


class ProviderDecision(str, Enum):
    TRUST = "trust"
    FALLBACK = "fallback"
    MANUAL_REVIEW = "manual_review"
    FAIL_CLOSED = "fail_closed"


@dataclass(slots=True, frozen=True)
class CapabilityHealthPolicy:
    fail_closed_on_empty: bool = False
    fail_closed_on_conflict: bool = False
    fail_closed_on_stale: bool = False
    compare_with_secondary: bool = False
    manual_review_on_unavailable: bool = False
    freshness_field: str = ""


CAPABILITY_HEALTH_POLICIES: dict[str, CapabilityHealthPolicy] = {
    "announcements": CapabilityHealthPolicy(
        fail_closed_on_empty=True,
        fail_closed_on_conflict=True,
        fail_closed_on_stale=True,
        compare_with_secondary=True,
        manual_review_on_unavailable=True,
        freshness_field="effective_trade_date",
    ),
    "market_bars": CapabilityHealthPolicy(
        fail_closed_on_stale=True,
        compare_with_secondary=True,
        manual_review_on_unavailable=True,
        freshness_field="trade_date",
    ),
    "capital_flow": CapabilityHealthPolicy(
        compare_with_secondary=True,
        manual_review_on_unavailable=True,
        freshness_field="trade_date",
    ),
    "northbound": CapabilityHealthPolicy(
        compare_with_secondary=True,
        manual_review_on_unavailable=True,
        freshness_field="trade_date",
    ),
    "verification_import": CapabilityHealthPolicy(
        manual_review_on_unavailable=True,
        freshness_field="verification_session_date",
    ),
    "intraday_events": CapabilityHealthPolicy(
        compare_with_secondary=True,
        manual_review_on_unavailable=True,
        freshness_field="event_time",
    ),
}


def capability_health_policy(capability: str) -> CapabilityHealthPolicy:
    return CAPABILITY_HEALTH_POLICIES.get(capability, CapabilityHealthPolicy())


@dataclass(slots=True)
class ProviderAttempt:
    source_type: str
    source_kind: str
    provider_name: str
    state: ProviderHealthState
    row_count: int = 0
    reason_codes: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_type": self.source_type,
            "source_kind": self.source_kind,
            "provider_name": self.provider_name,
            "state": self.state.value,
            "row_count": self.row_count,
            "reason_codes": list(self.reason_codes),
            "details": dict(self.details),
        }


@dataclass(slots=True)
class ProviderReadResult:
    capability: str
    state: ProviderHealthState
    rows: list[dict[str, Any]] = field(default_factory=list)
    selected_source_type: str = ""
    selected_provider_name: str = ""
    fallback_used: bool = False
    manual_review_required: bool = False
    fail_closed: bool = False
    decision: ProviderDecision = ProviderDecision.TRUST
    next_action: str = "accept_data"
    reason_codes: list[str] = field(default_factory=list)
    attempts: list[ProviderAttempt] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability": self.capability,
            "state": self.state.value,
            "selected_source_type": self.selected_source_type,
            "selected_provider_name": self.selected_provider_name,
            "fallback_used": self.fallback_used,
            "manual_review_required": self.manual_review_required,
            "fail_closed": self.fail_closed,
            "decision": self.decision.value,
            "next_action": self.next_action,
            "reason_codes": list(self.reason_codes),
            "row_count": len(self.rows),
            "attempts": [attempt.to_dict() for attempt in self.attempts],
        }


@dataclass(slots=True, frozen=True)
class ProviderCandidateSnapshot:
    source_type: str
    source_kind: str
    provider_name: str
    rows: list[dict[str, Any]]
    stale_reason: str | None = None
    conflict_reason: str | None = None


class ProviderHealthAdjudicator:
    def __init__(self, capability: str, policy: CapabilityHealthPolicy) -> None:
        self.capability = capability
        self.policy = policy

    def adjudicate_candidate(
        self,
        *,
        candidate: ProviderCandidateSnapshot,
        attempts: list[ProviderAttempt],
    ) -> ProviderReadResult | None:
        stale_reason = candidate.stale_reason
        conflict_reason = candidate.conflict_reason

        if stale_reason:
            attempts.append(
                ProviderAttempt(
                    source_type=candidate.source_type,
                    source_kind=candidate.source_kind,
                    provider_name=candidate.provider_name,
                    state=ProviderHealthState.STALE,
                    row_count=len(candidate.rows),
                    reason_codes=[stale_reason],
                )
            )
            if self.policy.fail_closed_on_stale:
                return None

        if conflict_reason:
            attempts.append(
                ProviderAttempt(
                    source_type=candidate.source_type,
                    source_kind=candidate.source_kind,
                    provider_name=candidate.provider_name,
                    state=ProviderHealthState.CONFLICTING,
                    row_count=len(candidate.rows),
                    reason_codes=[conflict_reason],
                )
            )
            if self.policy.fail_closed_on_conflict:
                return ProviderReadResult(
                    capability=self.capability,
                    state=ProviderHealthState.CONFLICTING,
                    rows=[],
                    selected_source_type=candidate.source_type,
                    selected_provider_name=candidate.provider_name,
                    fallback_used=candidate.source_type != "primary",
                    manual_review_required=True,
                    fail_closed=True,
                    decision=ProviderDecision.FAIL_CLOSED,
                    next_action="manual_review_required",
                    reason_codes=[conflict_reason],
                    attempts=attempts,
                )

        state = ProviderHealthState.HEALTHY if candidate.source_type == "primary" else ProviderHealthState.DEGRADED
        reason_codes: list[str] = []
        manual_review_required = candidate.source_type != "primary" and self.policy.manual_review_on_unavailable
        decision = ProviderDecision.TRUST if candidate.source_type == "primary" else ProviderDecision.FALLBACK

        if stale_reason and not self.policy.fail_closed_on_stale:
            state = ProviderHealthState.DEGRADED
            reason_codes.append(stale_reason)
            manual_review_required = True
            decision = ProviderDecision.MANUAL_REVIEW
        if conflict_reason and not self.policy.fail_closed_on_conflict:
            state = ProviderHealthState.DEGRADED
            reason_codes.append(conflict_reason)
            manual_review_required = True
            decision = ProviderDecision.MANUAL_REVIEW

        attempts.append(
            ProviderAttempt(
                source_type=candidate.source_type,
                source_kind=candidate.source_kind,
                provider_name=candidate.provider_name,
                state=state,
                row_count=len(candidate.rows),
                reason_codes=reason_codes,
            )
        )
        return ProviderReadResult(
            capability=self.capability,
            state=state,
            rows=candidate.rows,
            selected_source_type=candidate.source_type,
            selected_provider_name=candidate.provider_name,
            fallback_used=candidate.source_type != "primary",
            manual_review_required=manual_review_required,
            fail_closed=False,
            decision=decision,
            next_action="manual_review_required" if manual_review_required else "accept_data",
            reason_codes=reason_codes,
            attempts=attempts,
        )

    def finalize_unavailable(self, attempts: list[ProviderAttempt]) -> ProviderReadResult:
        reason_codes = _final_reason_codes(self.capability, attempts)
        manual_review_required = self.policy.manual_review_on_unavailable or self.policy.fail_closed_on_empty
        fail_closed = self.policy.fail_closed_on_empty
        decision = ProviderDecision.FAIL_CLOSED if fail_closed else ProviderDecision.MANUAL_REVIEW
        return ProviderReadResult(
            capability=self.capability,
            state=ProviderHealthState.UNAVAILABLE,
            rows=[],
            fallback_used=any(attempt.source_type != "primary" for attempt in attempts),
            manual_review_required=manual_review_required,
            fail_closed=fail_closed,
            decision=decision,
            next_action="manual_review_required",
            reason_codes=reason_codes,
            attempts=attempts,
        )


def _final_reason_codes(capability: str, attempts: list[ProviderAttempt]) -> list[str]:
    reasons: list[str] = []
    for attempt in attempts:
        reasons.extend(attempt.reason_codes)
    return sorted(set(reasons)) or [f"{capability.upper()}_UNAVAILABLE"]


def build_provider_health_overview(provider_health: dict[str, Any]) -> dict[str, Any]:
    states: dict[str, str] = {}
    degraded_capabilities: list[str] = []
    unavailable_capabilities: list[str] = []
    conflicting_capabilities: list[str] = []
    stale_capabilities: list[str] = []
    manual_review_capabilities: list[str] = []
    fail_closed_capabilities: list[str] = []
    fallback_capabilities: list[str] = []
    reason_codes: set[str] = set()

    for capability, payload in provider_health.items():
        if not isinstance(payload, dict):
            continue
        state = str(payload.get("state", "unavailable"))
        states[capability] = state
        reason_codes.update(payload.get("reason_codes", []))
        if bool(payload.get("fallback_used")):
            fallback_capabilities.append(capability)
        if bool(payload.get("manual_review_required")):
            manual_review_capabilities.append(capability)
        if bool(payload.get("fail_closed")):
            fail_closed_capabilities.append(capability)
        if state == ProviderHealthState.DEGRADED.value:
            degraded_capabilities.append(capability)
        elif state == ProviderHealthState.UNAVAILABLE.value:
            unavailable_capabilities.append(capability)
        elif state == ProviderHealthState.CONFLICTING.value:
            conflicting_capabilities.append(capability)
        elif state == ProviderHealthState.STALE.value:
            stale_capabilities.append(capability)

    if fail_closed_capabilities:
        overall = "fail_closed"
    elif conflicting_capabilities:
        overall = ProviderHealthState.CONFLICTING.value
    elif unavailable_capabilities:
        overall = ProviderHealthState.UNAVAILABLE.value
    elif stale_capabilities:
        overall = ProviderHealthState.STALE.value
    elif degraded_capabilities:
        overall = ProviderHealthState.DEGRADED.value
    else:
        overall = ProviderHealthState.HEALTHY.value

    return {
        "overall_state": overall,
        "states": states,
        "degraded_capabilities": sorted(degraded_capabilities),
        "unavailable_capabilities": sorted(unavailable_capabilities),
        "conflicting_capabilities": sorted(conflicting_capabilities),
        "stale_capabilities": sorted(stale_capabilities),
        "manual_review_capabilities": sorted(manual_review_capabilities),
        "fail_closed_capabilities": sorted(fail_closed_capabilities),
        "fallback_capabilities": sorted(fallback_capabilities),
        "reason_codes": sorted(reason_codes),
    }
