from __future__ import annotations

from datetime import datetime, time

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.models import EventEnvelope


def _parse_clock(value: str) -> time:
    hour, minute, second = (int(part) for part in value.split(":"))
    return time(hour=hour, minute=minute, second=second)


def _event_clock(value: str) -> time:
    iso_value = value.replace("Z", "+00:00")
    return time.fromisoformat(iso_value[11:19])


class IntradayEventPolicy:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def apply(
        self,
        events: list[EventEnvelope],
    ) -> tuple[list[EventEnvelope], list[dict[str, object]], dict[str, int]]:
        accepted: list[EventEnvelope] = []
        audit_rows: list[dict[str, object]] = []
        counts = {
            "accepted_events": 0,
            "rejected_events": 0,
            "stale_events": 0,
            "midday_rejections": 0,
            "session_boundary_rejections": 0,
            "out_of_order_rejections": 0,
            "suspended_events": 0,
        }
        last_event_time_by_symbol: dict[str, str] = {}
        start_time = _parse_clock(self.config.intraday.session.start_time)
        end_time = _parse_clock(self.config.intraday.session.end_time)
        midday_start = _parse_clock(self.config.intraday.session.midday_break_start)
        midday_end = _parse_clock(self.config.intraday.session.midday_break_end)

        for event in events:
            reason_codes = list(event.attributes.get("reason_codes", []))
            decision = "accepted"
            event_clock = _event_clock(event.event_time)
            previous_event_time = last_event_time_by_symbol.get(event.symbol)

            if self.config.intraday.session.reject_out_of_order_events and previous_event_time and event.event_time < previous_event_time:
                decision = "rejected"
                reason_codes.append("OUT_OF_ORDER_EVENT")
                counts["out_of_order_rejections"] += 1
            elif self.config.intraday.session.enforce_session_boundaries and (
                event_clock < start_time or event_clock > end_time
            ):
                decision = "rejected"
                reason_codes.append("OUTSIDE_TRADING_SESSION")
                counts["session_boundary_rejections"] += 1
            elif self.config.intraday.session.enforce_midday_break and midday_start <= event_clock < midday_end:
                decision = "rejected"
                reason_codes.append("MIDDAY_BREAK_EVENT")
                counts["midday_rejections"] += 1
            else:
                last_event_time_by_symbol[event.symbol] = event.event_time

            ingest_time = event.ingest_time.replace("Z", "+00:00")
            event_time = event.event_time.replace("Z", "+00:00")
            delta_seconds = int((datetime.fromisoformat(ingest_time) - datetime.fromisoformat(event_time)).total_seconds())
            if delta_seconds >= self.config.intraday.session.stale_after_seconds:
                reason_codes.append("INTRADAY_EVENT_STALE")
                counts["stale_events"] += 1
            if event.is_suspended:
                reason_codes.append("SUSPENDED_EVENT")
                counts["suspended_events"] += 1

            event.attributes["reason_codes"] = sorted(set(reason_codes))
            audit_rows.append(
                {
                    "symbol": event.symbol,
                    "event_time": event.event_time,
                    "decision": decision,
                    "reason_codes": sorted(set(reason_codes)),
                    "source": event.source,
                    "event_id": event.event_id,
                }
            )
            if decision == "accepted":
                accepted.append(event)
                counts["accepted_events"] += 1
            else:
                counts["rejected_events"] += 1

        return accepted, audit_rows, counts
