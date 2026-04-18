from __future__ import annotations

from datetime import datetime

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.models import EventEnvelope, MarketState


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class InMemoryMarketStateStore:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._states: dict[str, MarketState] = {}

    def apply(self, event: EventEnvelope) -> MarketState:
        previous = self._states.get(event.symbol)
        scoring = self.config.intraday.scoring
        intrabar_open = _as_float(event.attributes.get("open")) or (previous.session_open if previous else event.last_price)
        intrabar_high = _as_float(event.attributes.get("high")) or event.last_price
        intrabar_low = _as_float(event.attributes.get("low")) or event.last_price
        raw_volume = _as_float(event.attributes.get("volume")) or 0.0
        raw_amount = _as_float(event.attributes.get("amount")) or 0.0

        reference_price = previous.reference_price if previous else event.reference_price
        session_open = previous.session_open if previous else intrabar_open
        prior_session_high = previous.session_high if previous else max(session_open, reference_price)
        session_high = max(previous.session_high, intrabar_high) if previous else intrabar_high
        session_low = min(previous.session_low, intrabar_low) if previous else intrabar_low
        cumulative_volume = (previous.cumulative_volume if previous else 0.0) + raw_volume
        cumulative_amount = (previous.cumulative_amount if previous else 0.0) + raw_amount
        vwap_proxy = cumulative_volume <= 0 or cumulative_amount <= 0
        if vwap_proxy:
            previous_count = previous.event_count if previous else 0
            previous_vwap = previous.session_vwap if previous else event.last_price
            session_vwap = (
                ((previous_vwap * previous_count) + event.last_price) / (previous_count + 1)
                if previous_count
                else event.last_price
            )
        else:
            session_vwap = cumulative_amount / cumulative_volume
        price_change_pct = 0.0
        if reference_price:
            price_change_pct = ((event.last_price / reference_price) - 1.0) * 100.0
        pullback_from_high_pct = 0.0
        if session_high:
            pullback_from_high_pct = max(0.0, ((session_high - event.last_price) / session_high) * 100.0)
        last_vs_vwap_pct = 0.0
        if session_vwap:
            last_vs_vwap_pct = ((event.last_price / session_vwap) - 1.0) * 100.0
        local_break_level = max(reference_price, session_open, prior_session_high)
        local_break_distance_pct = 0.0
        if local_break_level:
            local_break_distance_pct = ((event.last_price / local_break_level) - 1.0) * 100.0
        staleness_seconds = (_parse_timestamp(event.ingest_time) - _parse_timestamp(event.event_time)).total_seconds()
        next_event_count = (previous.event_count + 1) if previous else 1
        vwap_hold = last_vs_vwap_pct >= scoring.vwap_hold_min_pct
        local_break_confirm = event.breakout_confirmed and local_break_distance_pct >= scoring.local_break_min_pct
        vol_surge = event.volume_ratio >= scoring.vol_surge_min
        turnover_ok = scoring.turnover_ok_min <= event.turnover_pct <= scoring.turnover_ok_max
        first_open_reseal = (
            next_event_count <= scoring.first_open_window_events
            and session_open > 0
            and session_low <= session_open * (1 - scoring.first_open_reseal_dip_pct / 100.0)
            and event.last_price >= max(session_open, session_vwap, reference_price) * (1 + scoring.first_open_reseal_reclaim_pct / 100.0)
        )
        breakout_anchor = max(reference_price, session_open)
        second_open_fail = (
            next_event_count <= scoring.second_open_fail_window_events
            and breakout_anchor > 0
            and session_high >= breakout_anchor * (1 + scoring.second_open_fail_attempt_pct / 100.0)
            and last_vs_vwap_pct <= -scoring.second_open_fail_below_vwap_pct
            and pullback_from_high_pct >= scoring.second_open_fail_pullback_pct
        )
        state = MarketState(
            symbol=event.symbol,
            trade_date=event.trade_date,
            event_time=event.event_time,
            ingest_time=event.ingest_time,
            last_price=event.last_price,
            reference_price=reference_price,
            session_open=round(session_open, 4),
            session_high=session_high,
            session_low=session_low,
            session_vwap=round(session_vwap, 4),
            vwap_proxy=vwap_proxy,
            cumulative_volume=round(cumulative_volume, 4),
            cumulative_amount=round(cumulative_amount, 4),
            price_change_pct=round(price_change_pct, 4),
            last_vs_vwap_pct=round(last_vs_vwap_pct, 4),
            local_break_level=round(local_break_level, 4),
            local_break_distance_pct=round(local_break_distance_pct, 4),
            pullback_from_high_pct=round(pullback_from_high_pct, 4),
            volume_ratio=event.volume_ratio,
            turnover_pct=event.turnover_pct,
            flow_strength=event.flow_strength,
            breakout_confirmed=event.breakout_confirmed,
            vwap_hold=vwap_hold,
            local_break_confirm=local_break_confirm,
            vol_surge=vol_surge,
            turnover_ok=turnover_ok,
            first_open_reseal=first_open_reseal,
            second_open_fail=second_open_fail,
            is_suspended=event.is_suspended,
            is_stale=staleness_seconds >= self.config.intraday.session.stale_after_seconds,
            event_count=next_event_count,
            source=event.source,
            source_refs=list(event.source_refs),
        )
        self._states[event.symbol] = state
        return state


def _as_float(value: object) -> float | None:
    if value in (None, "", "None", "null"):
        return None
    return float(value)
