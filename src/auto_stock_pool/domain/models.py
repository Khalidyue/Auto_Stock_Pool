from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum
from typing import Any

from auto_stock_pool.domain.enums import CandidateState, GateStatus, GateType, RunStatus


def serialize_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {k: serialize_value(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {k: serialize_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    return value


@dataclass(slots=True)
class SecurityMaster:
    symbol: str
    exchange: str
    board: str
    is_st: bool = False
    is_suspended: bool = False
    listing_date: str = ""
    industry_tags: list[str] = field(default_factory=list)
    tradable_flag: bool = True
    name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class AnnouncementEvent:
    symbol: str
    announcement_type: str
    publish_ts: str
    report_period: str
    headline: str
    source: str
    raw_ref: str
    effective_trade_date: str

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class FundamentalSnapshot:
    symbol: str
    as_of_date: str
    net_profit_yoy_lower: float
    growth_reason_tags: list[str] = field(default_factory=list)
    revenue_trend_score: float = 0.0
    profit_quality_flags: list[str] = field(default_factory=list)
    source: str = ""
    confidence: float = 1.0
    raw_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class MarketSnapshot:
    symbol: str
    trade_date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    adj_type: str = "none"
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class CapitalSnapshot:
    symbol: str
    trade_date: str
    volume_ratio: float | None = None
    turnover_pct: float | None = None
    net_main_inflow_5d: float | None = None
    northbound_net_buy_5d: float | None = None
    price_change_pct: float | None = None
    source: str = ""
    source_group: str = ""
    is_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class TechnicalSnapshot:
    symbol: str
    trade_date: str
    ma_5: float | None = None
    ma_10: float | None = None
    ma_20: float | None = None
    close_above_ma5: bool = False
    bull_stack: bool = False
    platform_breakout: bool = False
    breakout_with_volume: bool = False
    recent_overextension_flag: bool = False
    consecutive_large_gain_days: int = 0
    source: str = ""
    source_group: str = ""
    is_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class CandidateRecord:
    run_id: str
    trade_date: str
    symbol: str
    score_breakdown: dict[str, float] = field(default_factory=dict)
    rationale: list[str] = field(default_factory=list)
    risk_flags: list[str] = field(default_factory=list)
    candidate_state: CandidateState = CandidateState.SEEDED
    rank: int | None = None
    capital_status: GateStatus = GateStatus.PENDING
    technical_status: GateStatus = GateStatus.PENDING
    theme_tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class SecondaryVerificationRecord:
    candidate_run_id: str
    instrument_id: str
    selection_trade_date: str
    verification_session_date: str
    status: str
    reason_codes: list[str] = field(default_factory=list)
    verified_fields: dict[str, Any] = field(default_factory=dict)
    verification_source_group: str = ""

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class VerificationResult:
    run_id: str
    symbol: str
    gate_type: GateType
    status: GateStatus
    checked_fields: list[str] = field(default_factory=list)
    source_bundle: list[str] = field(default_factory=list)
    reason: str = ""
    reason_codes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class PaperOrderIntent:
    run_id: str
    trade_date: str
    symbol: str
    side: str
    intent_type: str
    sizing_rule_id: str
    price_reference: str
    mode: str
    status: str
    broker_adapter: str
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class DecisionRecord:
    symbol: str
    trade_date: str
    raw_refs: list[str] = field(default_factory=list)
    factor_values: dict[str, Any] = field(default_factory=dict)
    threshold_snapshot: dict[str, Any] = field(default_factory=dict)
    score_breakdown: dict[str, float] = field(default_factory=dict)
    gate_result: str = ""
    publish_result: str = ""
    reason_codes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class RunManifest:
    run_id: str
    trade_date: str
    verification_session_date: str | None
    status: RunStatus
    config_hash: str
    strategy_id: str
    stages: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    alerts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)
