"""Technical scoring for the premarket selector."""

from __future__ import annotations

from pratical_tools.models.indicators.daily import (
    breakout_confirmed,
    close_above_moving_average,
    compute_consecutive_large_gain_days,
    moving_average,
)
from pratical_tools.types import DailyBar


def score_technical_block(bars: list[DailyBar], config: dict[str, object]) -> tuple[float, list[str], list[str]]:
    """Score the latest daily setup using recent history."""

    if not bars:
        return 0.0, [], ["DAILY_BARS_MISSING"]

    latest = bars[-1]
    selected: list[str] = []
    rejected: list[str] = []
    score = 0.0
    ma_windows = list(config.get("ma_windows", [5, 10, 20]))
    ma_values = {window: moving_average(bars, int(window)) for window in ma_windows}

    ma5 = ma_values.get(5)
    ma10 = ma_values.get(10)
    ma20 = ma_values.get(20)
    if close_above_moving_average(latest, ma5):
        score += 15.0
        selected.append("close_above_ma5")
    else:
        rejected.append("CLOSE_BELOW_MA5")
    if ma5 is not None and ma10 is not None and ma20 is not None and ma5 > ma10 > ma20:
        score += 20.0
        selected.append("bull_stack")
    else:
        rejected.append("MA_BULL_STACK_MISSING")

    breakout, breakout_with_volume = breakout_confirmed(bars, int(config.get("breakout_lookback_days", 20)))
    if breakout:
        score += 20.0
        selected.append("breakout_confirmed")
    if breakout_with_volume:
        score += 15.0
        selected.append("breakout_with_volume")

    if latest.volume_ratio is not None and latest.volume_ratio >= float(config.get("volume_ratio_min", 1.5)):
        score += 10.0
        selected.append(f"volume_ratio={latest.volume_ratio:.2f}")
    if latest.turnover_rate is not None and latest.turnover_rate >= float(config.get("turnover_rate_min", 1.0)):
        score += 10.0
        selected.append(f"turnover_rate={latest.turnover_rate:.2f}")
    if latest.pct_chg is not None and latest.pct_chg >= float(config.get("pct_chg_min", 2.0)):
        score += 10.0
        selected.append(f"pct_chg={latest.pct_chg:.2f}")

    consecutive_large_gain_days = compute_consecutive_large_gain_days(
        bars,
        float(config.get("large_gain_threshold_pct", 5.0)),
    )
    if consecutive_large_gain_days > int(config.get("max_consecutive_large_gain_days", 2)):
        rejected.append("CONSECUTIVE_LARGE_GAIN_DAYS_EXCEEDED")
    else:
        score += 10.0
        selected.append(f"consecutive_large_gain_days={consecutive_large_gain_days}")
    return round(min(score, 100.0), 4), selected, rejected
