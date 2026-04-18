from __future__ import annotations

from typing import Protocol

from ..intraday.models import (
    ActionRecommendation,
    AlertDecision,
    DecisionOutputBundle,
    EventEnvelope,
    MarketState,
    ScoreSnapshot,
    SessionSeed,
    SessionSeedRecord,
    SignalTransition,
)


class PremarketSeedProvider(Protocol):
    def get_session_seed(self, trade_date: str, verification_session_date: str | None = None) -> SessionSeed: ...


class IntradayEventProvider(Protocol):
    def stream_session(
        self,
        trade_date: str,
        symbols: list[str],
        event_path: str | None = None,
    ) -> list[EventEnvelope]: ...


class MarketStateStorePort(Protocol):
    def apply(self, event: EventEnvelope) -> MarketState: ...


class SignalStateMachinePort(Protocol):
    def on_event(
        self,
        *,
        previous_state: str,
        market_state: MarketState,
        seed_profile: object,
        score_snapshot: ScoreSnapshot,
    ) -> SignalTransition: ...


class CompositeScoreEnginePort(Protocol):
    def update(
        self,
        seed_profile: object,
        market_state: MarketState,
        signal_state: str,
        previous_snapshot: ScoreSnapshot | None = None,
    ) -> ScoreSnapshot: ...


class DecisionOutputEnginePort(Protocol):
    def evaluate(
        self,
        *,
        trade_date: str,
        event: EventEnvelope,
        seed_profile: SessionSeedRecord,
        market_state: MarketState,
        transition: SignalTransition,
        score_snapshot: ScoreSnapshot,
        provider_context: dict[str, object],
        provider_overview: dict[str, object],
    ) -> DecisionOutputBundle: ...
