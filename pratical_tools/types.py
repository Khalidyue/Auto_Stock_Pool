"""Shared dataclasses for the lightweight personal tool."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum
from typing import Any


def serialize_value(value: Any) -> Any:
    """Convert nested dataclasses and enums into JSON-serializable values."""

    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {key: serialize_value(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {key: serialize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    return value


@dataclass(slots=True)
class SecurityRecord:
    symbol: str
    name: str
    exchange: str
    board: str
    is_st: bool = False
    is_suspended: bool = False
    listing_date: str = ""
    industry_hint: str = ""
    concept_hints: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class DailyBar:
    symbol: str
    name: str
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    pct_chg: float | None
    turnover_rate: float | None
    volume_ratio: float | None
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class CapitalSnapshot:
    symbol: str
    date: str
    volume_ratio: float | None
    turnover_rate: float | None
    net_main_inflow_5d: float | None
    northbound_net_buy_5d: float | None
    pct_chg: float | None
    source: str
    is_low_confidence: bool = False

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class FinancialSnapshot:
    symbol: str
    report_date: str
    net_profit_yoy: float | None
    revenue_yoy: float | None
    source: str
    is_missing: bool
    profit_quality_flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class SectorMembership:
    symbol: str
    sector_type: str
    sector_name: str
    is_custom: bool
    source: str

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class PremarketCandidate:
    symbol: str
    name: str
    sector: str
    sector_type: str
    performance_score: float
    technical_score: float
    capital_score: float
    total_score: float
    rank: int | None
    passed_filters: list[str] = field(default_factory=list)
    reject_reasons: list[str] = field(default_factory=list)
    selected_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class IntradayBar:
    symbol: str
    name: str
    ts: str
    open: float
    high: float
    low: float
    last_price: float
    volume: float
    amount: float
    turnover_rate_intraday: float | None
    reference_price: float | None
    source: str

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class BoardStateAssessment:
    state: str
    is_approximate: bool
    note: str

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class IntradaySnapshot:
    symbol: str
    name: str
    ts: str
    last_price: float
    volume: float
    amount: float
    vwap: float
    turnover_rate_intraday: float | None
    local_breakout: bool
    board_state: BoardStateAssessment
    price_vs_vwap: float

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class AlertEvent:
    symbol: str
    ts: str
    level: str
    event_type: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)


@dataclass(slots=True)
class ArtifactEnvelope:
    config_hash: str
    config_version: str
    generated_at: str
    data_mode: str
    payload: Any

    def to_dict(self) -> dict[str, Any]:
        return serialize_value(self)
