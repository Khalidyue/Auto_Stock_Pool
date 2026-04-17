from __future__ import annotations

from typing import Protocol

from auto_stock_pool.domain.models import PaperOrderIntent


class ExecutionIntentPort(Protocol):
    def submit_order(self, intent: PaperOrderIntent) -> dict: ...
