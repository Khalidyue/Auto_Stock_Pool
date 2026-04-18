from __future__ import annotations

from typing import Any

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.models import EventEnvelope
from auto_stock_pool.schemas.provider_records import map_provider_rows


class IntradayEventNormalizer:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def to_events(
        self,
        rows: list[dict[str, Any]],
        *,
        trade_date: str,
        symbols: list[str],
        provider_name: str,
        reference_prices: dict[str, float | None] | None = None,
        schema_name: str = "canonical_intraday_events_v1",
    ) -> tuple[list[EventEnvelope], list[dict[str, Any]]]:
        symbol_set = set(symbols)
        normalized_rows = map_provider_rows(
            "intraday_events",
            rows,
            schema_name=schema_name,
            provider_name=provider_name,
        )
        references = reference_prices or {}
        events: list[EventEnvelope] = []
        audit_rows: list[dict[str, Any]] = []
        for row in normalized_rows:
            symbol = str(row.get("symbol", "")).strip()
            if symbol_set and symbol not in symbol_set:
                audit_rows.append(
                    {
                        "symbol": symbol,
                        "event_time": row.get("event_time", ""),
                        "decision": "skipped",
                        "reason_codes": ["SYMBOL_NOT_IN_SESSION_SEED"],
                        "provider_name": provider_name,
                    }
                )
                continue
            attributes = dict(row.get("attributes") or {})
            reason_codes: list[str] = list(attributes.get("reason_codes", [])) + list(row.get("reason_codes", []))
            reference_price = row.get("reference_price")
            if reference_price in (None, 0, 0.0):
                fallback_price = references.get(symbol)
                if fallback_price not in (None, 0, 0.0):
                    reference_price = float(fallback_price)
                    reason_codes.append("REFERENCE_PRICE_FROM_SEED")
                else:
                    reference_price = float(row.get("last_price", 0.0))
                    reason_codes.append("REFERENCE_PRICE_FALLBACK_TO_LAST_PRICE")
            volume_ratio = row.get("volume_ratio")
            if volume_ratio is None:
                volume_ratio = 0.0
                reason_codes.append("VOLUME_RATIO_MISSING_DEFAULTED")
            turnover_pct = row.get("turnover_pct")
            if turnover_pct is None:
                turnover_pct = 0.0
                reason_codes.append("TURNOVER_PCT_MISSING_DEFAULTED")
            flow_strength = row.get("flow_strength")
            if flow_strength is None:
                flow_strength = 0.0
                reason_codes.append("FLOW_STRENGTH_MISSING_DEFAULTED")
            source_refs = row.get("source_refs") or [f"{provider_name}:{row.get('event_time', '')}"]
            if not isinstance(source_refs, list):
                source_refs = [str(source_refs)]
            event = EventEnvelope(
                event_id=str(row.get("event_id") or f"{symbol}:{row.get('event_time', '')}"),
                trade_date=trade_date,
                symbol=symbol,
                event_time=str(row["event_time"]),
                ingest_time=str(row.get("ingest_time") or row["event_time"]),
                event_type=str(row.get("event_type") or "minute_bar"),
                source=str(row.get("source") or provider_name),
                last_price=float(row["last_price"]),
                reference_price=float(reference_price),
                volume_ratio=float(volume_ratio),
                turnover_pct=float(turnover_pct),
                flow_strength=float(flow_strength),
                breakout_confirmed=bool(row.get("breakout_confirmed", False)),
                is_suspended=bool(row.get("is_suspended", False)),
                source_refs=[str(item) for item in source_refs],
                attributes={
                    **attributes,
                    "reason_codes": sorted(set(reason_codes)),
                    "open": row.get("open"),
                    "high": row.get("high"),
                    "low": row.get("low"),
                    "amount": row.get("amount"),
                    "volume": row.get("volume"),
                },
            )
            events.append(event)
            audit_rows.append(
                {
                    "symbol": symbol,
                    "event_time": event.event_time,
                    "decision": "normalized",
                    "reason_codes": reason_codes,
                    "provider_name": provider_name,
                }
            )
        return events, audit_rows
