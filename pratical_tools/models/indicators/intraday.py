"""Intraday indicators reused by the monitoring service."""

from __future__ import annotations

from pratical_tools.types import IntradayBar


def compute_vwap(bars: list[IntradayBar]) -> float:
    """Compute a cumulative VWAP from minute bars."""

    total_volume = sum(max(bar.volume, 0.0) for bar in bars)
    if total_volume <= 0:
        return bars[-1].last_price if bars else 0.0
    total_amount = sum(max(bar.amount, 0.0) for bar in bars)
    return total_amount / total_volume


def compute_local_breakout(bars: list[IntradayBar], lookback: int) -> tuple[bool, float]:
    """Return a local breakout flag and the latest distance to recent high."""

    if not bars:
        return False, 0.0
    latest = bars[-1]
    window = bars[-lookback - 1 : -1] if len(bars) > 1 else []
    if not window:
        return False, 0.0
    local_high = max(item.high for item in window)
    if local_high <= 0:
        return False, 0.0
    distance_pct = ((latest.last_price - local_high) / local_high) * 100.0
    return latest.last_price > local_high, distance_pct
