from __future__ import annotations

from typing import Protocol

from auto_stock_pool.domain.models import CandidateRecord


class StrategyEnginePort(Protocol):
    def run(self, trade_date: str) -> list[CandidateRecord]: ...
