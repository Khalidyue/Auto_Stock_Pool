from __future__ import annotations

from typing import Protocol

from ..domain.models import CandidateRecord


class StrategyEnginePort(Protocol):
    def run(self, trade_date: str) -> list[CandidateRecord]: ...
