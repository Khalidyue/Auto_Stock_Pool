from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.events.normalizer import IntradayEventNormalizer
from auto_stock_pool.intraday.events.provider import LocalIntradayEventProvider
from auto_stock_pool.intraday.models import EventEnvelope, SessionSeed
from auto_stock_pool.providers.factory import ProviderChain
from auto_stock_pool.providers.health import ProviderDecision, ProviderHealthState, build_provider_health_overview


@dataclass(slots=True)
class IntradaySourceReadResult:
    source_mode: str
    events: list[EventEnvelope] = field(default_factory=list)
    provider_health: dict[str, Any] = field(default_factory=dict)
    provider_health_overview: dict[str, Any] = field(default_factory=dict)
    audit_rows: list[dict[str, Any]] = field(default_factory=list)
    source_issue_symbols: list[str] = field(default_factory=list)


class IntradayEventSourceReader:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.local_provider = LocalIntradayEventProvider(config)
        self.normalizer = IntradayEventNormalizer(config)
        self.provider_chain = ProviderChain(config, "intraday_events")

    def resolve_mode(self, event_source: str | None = None) -> str:
        if not event_source or event_source == "profile":
            return self.config.intraday.session.event_source_mode
        return event_source

    def read(
        self,
        *,
        trade_date: str,
        session_seed: SessionSeed,
        event_path: str | None = None,
        event_source: str | None = None,
    ) -> IntradaySourceReadResult:
        mode = self.resolve_mode(event_source)
        if mode == "replay":
            return self._read_replay(trade_date=trade_date, session_seed=session_seed, event_path=event_path)
        if mode == "real":
            return self._read_real(trade_date=trade_date, session_seed=session_seed, event_path=event_path)
        raise ValueError(f"Unsupported intraday event source mode: {mode}")

    def _read_replay(
        self,
        *,
        trade_date: str,
        session_seed: SessionSeed,
        event_path: str | None,
    ) -> IntradaySourceReadResult:
        reference_prices = self._reference_prices(session_seed)
        events = self.local_provider.stream_session(
            trade_date=trade_date,
            symbols=session_seed.symbols,
            event_path=event_path,
            reference_prices=reference_prices,
        )
        provider_health = {
            "intraday_events": {
                "capability": "intraday_events",
                "state": ProviderHealthState.HEALTHY.value,
                "selected_source_type": "primary",
                "selected_provider_name": "local_intraday_replay",
                "fallback_used": False,
                "manual_review_required": False,
                "fail_closed": False,
                "decision": ProviderDecision.TRUST.value,
                "next_action": "accept_data",
                "reason_codes": [],
                "row_count": len(events),
                "attempts": [],
            }
        }
        return IntradaySourceReadResult(
            source_mode="replay",
            events=events,
            provider_health=provider_health,
            provider_health_overview=build_provider_health_overview(provider_health),
            audit_rows=[
                {
                    "symbol": event.symbol,
                    "event_time": event.event_time,
                    "decision": "loaded_replay",
                    "reason_codes": list(event.attributes.get("reason_codes", [])),
                    "source": event.source,
                    "event_id": event.event_id,
                }
                for event in events
            ],
        )

    def _read_real(
        self,
        *,
        trade_date: str,
        session_seed: SessionSeed,
        event_path: str | None,
    ) -> IntradaySourceReadResult:
        canonical_events: list[EventEnvelope] = []
        audit_rows: list[dict[str, Any]] = []
        symbol_health: dict[str, Any] = {}
        reason_codes: set[str] = set()
        source_issue_symbols: set[str] = set()
        fallback_used = False
        reference_prices = self._reference_prices(session_seed)

        for symbol in session_seed.symbols:
            read_result = self.provider_chain.read_result(
                {
                    "instrument": symbol,
                    "trade_date": trade_date,
                    "start_date": trade_date,
                    "end_date": trade_date,
                }
            )
            symbol_health[symbol] = read_result.to_dict()
            reason_codes.update(read_result.reason_codes)
            events, normalized_audit = self.normalizer.to_events(
                read_result.rows,
                trade_date=trade_date,
                symbols=[symbol],
                provider_name=read_result.selected_provider_name or "intraday_events",
                reference_prices=reference_prices,
            )
            audit_rows.extend(normalized_audit)
            if read_result.state != ProviderHealthState.HEALTHY or read_result.manual_review_required or read_result.fallback_used:
                source_issue_symbols.add(symbol)
            if not events and self.config.intraday.session.allow_replay_fallback_on_error:
                replay_events = self.local_provider.stream_session(
                    trade_date=trade_date,
                    symbols=[symbol],
                    event_path=event_path,
                    reference_prices=reference_prices,
                )
                if replay_events:
                    fallback_used = True
                    source_issue_symbols.add(symbol)
                    reason_codes.add("REPLAY_FALLBACK_USED")
                    for replay_event in replay_events:
                        replay_event.attributes["reason_codes"] = sorted(
                            set(replay_event.attributes.get("reason_codes", []) + ["REPLAY_FALLBACK_USED"])
                        )
                    canonical_events.extend(replay_events)
                    audit_rows.extend(
                        {
                            "symbol": replay_event.symbol,
                            "event_time": replay_event.event_time,
                            "decision": "loaded_replay_fallback",
                            "reason_codes": list(replay_event.attributes.get("reason_codes", [])),
                            "source": replay_event.source,
                            "event_id": replay_event.event_id,
                        }
                        for replay_event in replay_events
                    )
                    continue
            canonical_events.extend(events)

        provider_state = ProviderHealthState.HEALTHY.value
        if any(payload.get("state") == ProviderHealthState.UNAVAILABLE.value for payload in symbol_health.values()):
            provider_state = ProviderHealthState.DEGRADED.value if fallback_used else ProviderHealthState.UNAVAILABLE.value
        elif any(payload.get("manual_review_required") for payload in symbol_health.values()):
            provider_state = ProviderHealthState.DEGRADED.value
        elif fallback_used:
            provider_state = ProviderHealthState.DEGRADED.value

        manual_review_required = any(payload.get("manual_review_required") for payload in symbol_health.values())
        fail_closed = provider_state == ProviderHealthState.UNAVAILABLE.value and not fallback_used
        provider_health = {
            "intraday_events": {
                "capability": "intraday_events",
                "state": provider_state,
                "selected_source_type": "mixed" if fallback_used else "primary",
                "selected_provider_name": "eastmoney_intraday_minute_http" if symbol_health else "",
                "fallback_used": fallback_used,
                "manual_review_required": manual_review_required,
                "fail_closed": fail_closed,
                "decision": (
                    ProviderDecision.FAIL_CLOSED.value
                    if fail_closed
                    else ProviderDecision.MANUAL_REVIEW.value
                    if manual_review_required or fallback_used
                    else ProviderDecision.TRUST.value
                ),
                "next_action": "manual_review_required" if manual_review_required and not fallback_used else "accept_data",
                "reason_codes": sorted(reason_codes),
                "row_count": len(canonical_events),
                "attempts": [],
                "symbol_states": symbol_health,
            }
        }
        return IntradaySourceReadResult(
            source_mode="real",
            events=canonical_events,
            provider_health=provider_health,
            provider_health_overview=build_provider_health_overview(provider_health),
            audit_rows=audit_rows,
            source_issue_symbols=sorted(source_issue_symbols),
        )

    def _reference_prices(self, session_seed: SessionSeed) -> dict[str, float | None]:
        return {
            record.symbol: float(record.static_score_breakdown.get("reference_price"))
            if record.static_score_breakdown.get("reference_price") not in (None, "")
            else None
            for record in session_seed.records
        }
