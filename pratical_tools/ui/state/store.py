"""Simple UI state container."""

from __future__ import annotations

from dataclasses import dataclass, field

from pratical_tools.types import AlertEvent, IntradaySnapshot, PremarketCandidate


@dataclass(slots=True)
class UiState:
    data_mode: str
    premarket_candidates: list[PremarketCandidate] = field(default_factory=list)
    intraday_snapshots: list[IntradaySnapshot] = field(default_factory=list)
    alerts: list[AlertEvent] = field(default_factory=list)
    selected_symbol: str = ""
    last_fetch_time: str = ""
    status_message: str = ""
