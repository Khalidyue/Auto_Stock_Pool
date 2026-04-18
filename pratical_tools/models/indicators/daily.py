"""Daily indicators reused by the premarket service."""

from __future__ import annotations

from pratical_tools.types import DailyBar


def moving_average(bars: list[DailyBar], window: int) -> float | None:
    """Compute a moving average on the latest window."""

    if len(bars) < window:
        return None
    values = [bar.close for bar in bars[-window:]]
    return sum(values) / window


def close_above_moving_average(bar: DailyBar, average: float | None) -> bool:
    """Return whether the close is above the given average."""

    return average is not None and bar.close > average


def breakout_confirmed(bars: list[DailyBar], lookback_days: int) -> tuple[bool, bool]:
    """Return breakout status and breakout-with-volume confirmation."""

    if len(bars) < 2:
        return False, False
    latest = bars[-1]
    prior_window = bars[-lookback_days - 1 : -1] if len(bars) > 1 else []
    if not prior_window:
        return False, False
    highest_close = max(item.close for item in prior_window)
    recent_volumes = [item.volume for item in bars[-6:-1]] or [bars[-1].volume]
    average_volume = sum(recent_volumes) / len(recent_volumes)
    broke_out = latest.close > highest_close
    return broke_out, bool(broke_out and latest.volume > average_volume)


def compute_consecutive_large_gain_days(bars: list[DailyBar], threshold_pct: float) -> int:
    """Count consecutive large up days ending at the latest bar."""

    if len(bars) < 2:
        return 0
    count = 0
    cursor = len(bars) - 1
    while cursor > 0:
        prev_close = bars[cursor - 1].close
        if prev_close <= 0:
            break
        pct = ((bars[cursor].close - prev_close) / prev_close) * 100.0
        if pct >= threshold_pct:
            count += 1
            cursor -= 1
            continue
        break
    return count
