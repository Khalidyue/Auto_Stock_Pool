from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from auto_stock_pool.domain.enums import RunStatus
from auto_stock_pool.domain.models import serialize_value


class SignalState(str, Enum):
    IDLE = "IDLE"
    WATCH = "WATCH"
    ARMED = "ARMED"
    TRIGGERED = "TRIGGERED"
    DEFENSE = "DEFENSE"
    INVALIDATED = "INVALIDATED"


class AlertTier(str, Enum):
    WATCH = "watch"
    TRIGGER = "trigger"
    DEFENSE = "defense"
    INFO = "info"


class AlertType(str, Enum):
    WATCH_ALERT = "watch_alert"
    TRIGGER_ALERT = "trigger_alert"
    DEFENSE_ALERT = "defense_alert"
    INFO_ALERT = "info_alert"


class RecommendationType(str, Enum):
    CONTINUE_WATCH = "continue_watch"
    NEAR_TRIGGER_PREPARE = "near_trigger_prepare"
    TRIGGER_CONFIRM_ATTENTION = "trigger_confirm_attention"
    DEFENSE_REDUCE_ATTENTION = "defense_reduce_attention"
    INVALIDATION_EXIT_REVIEW = "invalidation_exit_review"
    NONE = "no_recommendation"


class RecommendationUrgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(slots=True)
class SessionSeedRecord:
    symbol: str
    seed_tier: str
    candidate_state: str
    static_score: float
    static_score_breakdown: dict[str, float] = field(default_factory=dict)
    rationale: list[str] = field(default_factory=list)
    risk_flags: list[str] = field(default_factory=list)
    theme_tags: list[str] = field(default_factory=list)
    seed_source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class SessionSeed:
    run_id: str
    trade_date: str
    verification_session_date: str | None
    seed_source: str
    symbols: list[str] = field(default_factory=list)
    records: list[SessionSeedRecord] = field(default_factory=list)
    excluded_symbols: list[str] = field(default_factory=list)
    provider_health: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)

    def record_by_symbol(self) -> dict[str, SessionSeedRecord]:
        return {record.symbol: record for record in self.records}

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class EventEnvelope:
    event_id: str
    trade_date: str
    symbol: str
    event_time: str
    ingest_time: str
    event_type: str
    source: str
    last_price: float
    reference_price: float
    volume_ratio: float = 0.0
    turnover_pct: float = 0.0
    flow_strength: float = 0.0
    breakout_confirmed: bool = False
    is_suspended: bool = False
    source_refs: list[str] = field(default_factory=list)
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class MarketState:
    symbol: str
    trade_date: str
    event_time: str
    ingest_time: str
    last_price: float
    reference_price: float
    session_open: float
    session_high: float
    session_low: float
    session_vwap: float
    vwap_proxy: bool
    cumulative_volume: float
    cumulative_amount: float
    price_change_pct: float
    last_vs_vwap_pct: float
    local_break_level: float
    local_break_distance_pct: float
    pullback_from_high_pct: float
    volume_ratio: float
    turnover_pct: float
    flow_strength: float
    breakout_confirmed: bool
    vwap_hold: bool
    local_break_confirm: bool
    vol_surge: bool
    turnover_ok: bool
    first_open_reseal: bool
    second_open_fail: bool
    is_suspended: bool
    is_stale: bool
    event_count: int
    source: str
    source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class SignalTransition:
    symbol: str
    event_time: str
    from_state: SignalState
    to_state: SignalState
    changed: bool
    reason_codes: list[str] = field(default_factory=list)
    explanation: str = ""
    source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class ScoreSnapshot:
    symbol: str
    event_time: str
    total_score: float
    previous_total_score: float | None = None
    score_delta: float = 0.0
    static_component_breakdown: dict[str, float] = field(default_factory=dict)
    dynamic_component_breakdown: dict[str, float] = field(default_factory=dict)
    penalty_breakdown: dict[str, float] = field(default_factory=dict)
    component_scores: dict[str, float] = field(default_factory=dict)
    threshold_snapshot: dict[str, float] = field(default_factory=dict)
    reason_codes: list[str] = field(default_factory=list)
    delta_explanation: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class DecisionEvidence:
    trade_date: str
    event_id: str
    event_time: str
    symbol: str
    reason_codes: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)
    score_snapshot: dict[str, Any] = field(default_factory=dict)
    signal_transition: dict[str, Any] = field(default_factory=dict)
    provider_context: dict[str, Any] = field(default_factory=dict)
    operator_context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class AlertDecision:
    alert_key: str
    event_id: str
    alert_type: AlertType
    alert_tier: AlertTier
    symbol: str
    event_time: str
    signal_state: SignalState
    should_emit: bool
    cooldown_active: bool
    message: str
    reason_codes: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)
    score_total: float = 0.0
    score_snapshot: dict[str, Any] = field(default_factory=dict)
    cooldown_decision: dict[str, Any] = field(default_factory=dict)
    suppression_decision: dict[str, Any] = field(default_factory=dict)
    escalation_decision: dict[str, Any] = field(default_factory=dict)
    evidence: DecisionEvidence | None = None

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class ActionRecommendation:
    recommendation_key: str
    recommendation_type: RecommendationType
    symbol: str
    event_id: str
    event_time: str
    signal_state: SignalState
    prerequisites: list[str] = field(default_factory=list)
    invalidation_conditions: list[str] = field(default_factory=list)
    confidence: float = 0.0
    urgency: RecommendationUrgency = RecommendationUrgency.LOW
    reason_codes: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)
    score_snapshot: dict[str, Any] = field(default_factory=dict)
    operator_explanation: str = ""
    should_publish: bool = True
    suppression_decision: dict[str, Any] = field(default_factory=dict)
    disclaimer: str = "paper-only / semi-auto suggestion only"
    evidence: DecisionEvidence | None = None

    @property
    def action(self) -> str:
        return self.recommendation_type.value

    @property
    def rationale(self) -> str:
        return self.operator_explanation

    @property
    def preconditions(self) -> list[str]:
        return self.prerequisites

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


DefenseRecommendation = ActionRecommendation


@dataclass(slots=True)
class DecisionTrace:
    symbol: str
    event_id: str
    event_time: str
    candidate_alert_type: str = ""
    candidate_recommendation_type: str = ""
    evidence_strength_delta: float = 0.0
    cooldown_decision: dict[str, Any] = field(default_factory=dict)
    dedupe_decision: dict[str, Any] = field(default_factory=dict)
    suppression_decision: dict[str, Any] = field(default_factory=dict)
    escalation_decision: dict[str, Any] = field(default_factory=dict)
    final_output_state: dict[str, Any] = field(default_factory=dict)
    reason_codes: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class DecisionOutputBundle:
    alert_decision: AlertDecision
    action_recommendation: ActionRecommendation | None
    decision_trace: DecisionTrace

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class AttributionRecord:
    symbol: str
    event_time: str
    signal_state: SignalState
    total_score: float
    alert_tier: str
    explanation: str
    reason_codes: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class ReplayFrame:
    symbol: str
    trade_date: str
    event: EventEnvelope
    market_state: MarketState
    transition: SignalTransition
    score_snapshot: ScoreSnapshot
    alert_decision: AlertDecision
    recommendation: ActionRecommendation | None = None
    decision_trace: DecisionTrace | None = None
    attribution: AttributionRecord | None = None

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class IntradaySessionManifest:
    run_id: str
    trade_date: str
    seed_run_id: str
    status: RunStatus
    config_hash: str
    stages: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    alerts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class IntradaySessionResult:
    manifest: IntradaySessionManifest
    session_seed: SessionSeed
    source_mode: str = "replay"
    frames: list[ReplayFrame] = field(default_factory=list)
    canonical_events: list[EventEnvelope] = field(default_factory=list)
    event_audit_rows: list[dict[str, Any]] = field(default_factory=list)
    alerts: list[AlertDecision] = field(default_factory=list)
    suppressed_alerts: list[AlertDecision] = field(default_factory=list)
    recommendations: list[ActionRecommendation] = field(default_factory=list)
    attributions: list[AttributionRecord] = field(default_factory=list)
    provider_health: dict[str, Any] = field(default_factory=dict)
    provider_health_overview: dict[str, Any] = field(default_factory=dict)
    decision_summary: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)

    def fingerprint_payload(self) -> dict[str, Any]:
        return {
            "manifest": asdict(self.manifest),
            "summary": self.summary,
            "decision_summary": self.decision_summary,
            "frames": [frame.to_dict() for frame in self.frames],
            "alerts": [alert.to_dict() for alert in self.alerts],
            "suppressed_alerts": [alert.to_dict() for alert in self.suppressed_alerts],
            "recommendations": [item.to_dict() for item in self.recommendations],
        }
