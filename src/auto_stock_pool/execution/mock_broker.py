from __future__ import annotations

from ..domain.models import PaperOrderIntent


class MockBrokerAdapter:
    def submit_order(self, intent: PaperOrderIntent) -> dict:
        return {
            "run_id": intent.run_id,
            "symbol": intent.symbol,
            "mode": intent.mode,
            "status": "simulated",
            "price_reference": intent.price_reference,
            "broker_adapter": "mock",
        }
