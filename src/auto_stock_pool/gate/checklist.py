from __future__ import annotations

from auto_stock_pool.config.schema import StrategyConfig


CRITICAL_VERIFICATION_FIELDS = [
    "price_up_with_volume",
    "volume_ratio_value",
    "turnover_rate_value",
    "ma_5",
    "ma_10",
    "ma_20",
    "ma_bullish_alignment",
    "breakout_platform_flag",
    "breakout_confirmed_by_volume",
    "consecutive_large_gain_days",
]


def missing_critical_fields(verified_fields: dict[str, object]) -> list[str]:
    return [field for field in CRITICAL_VERIFICATION_FIELDS if verified_fields.get(field) in (None, "")]


def evaluate_capital_gate(fields: dict[str, object], config: StrategyConfig) -> list[str]:
    reasons: list[str] = []
    volume_ratio = fields.get("volume_ratio_value")
    turnover = fields.get("turnover_rate_value")
    price_up = fields.get("price_up_with_volume")

    if config.capital.require_positive_price_move and not price_up:
        reasons.append("CAPITAL_PRICE_VOLUME_CONFIRMATION_FAILED")
    if volume_ratio is None:
        reasons.append("CAPITAL_VOLUME_RATIO_MISSING")
    else:
        volume_ratio = float(volume_ratio)
        if volume_ratio > config.capital.volume_ratio_reject_above:
            reasons.append("CAPITAL_VOLUME_RATIO_HARD_REJECT")
        elif not (config.capital.volume_ratio_min <= volume_ratio <= config.capital.volume_ratio_max):
            reasons.append("CAPITAL_VOLUME_RATIO_OUT_OF_RANGE")
    if turnover is None:
        reasons.append("CAPITAL_TURNOVER_MISSING")
    else:
        turnover_pct = float(turnover) * 100 if float(turnover) <= 1 else float(turnover)
        if not (config.capital.turnover_pct_min <= turnover_pct <= config.capital.turnover_pct_max):
            reasons.append("CAPITAL_TURNOVER_OUT_OF_RANGE")
    return reasons


def evaluate_technical_gate(fields: dict[str, object], config: StrategyConfig) -> list[str]:
    reasons: list[str] = []
    close_value = fields.get("close_value")
    ma_5 = fields.get("ma_5")
    ma_10 = fields.get("ma_10")
    ma_20 = fields.get("ma_20")
    bull = fields.get("ma_bullish_alignment")
    breakout = fields.get("breakout_platform_flag")
    breakout_volume = fields.get("breakout_confirmed_by_volume")
    consecutive_large_gain_days = int(fields.get("consecutive_large_gain_days", 0))

    if config.technical.require_close_above_ma5 and (close_value is None or ma_5 is None or float(close_value) <= float(ma_5)):
        reasons.append("TECHNICAL_CLOSE_BELOW_MA5")
    if config.technical.require_bull_stack and not bull:
        reasons.append("TECHNICAL_BULL_STACK_MISSING")
    if not breakout:
        reasons.append("TECHNICAL_BREAKOUT_MISSING")
    if config.technical.require_breakout_volume_confirmation and not breakout_volume:
        reasons.append("TECHNICAL_BREAKOUT_VOLUME_CONFIRMATION_MISSING")
    if consecutive_large_gain_days > config.technical.max_consecutive_large_gain_days:
        reasons.append("TECHNICAL_OVEREXTENDED")
    if ma_5 is None or ma_10 is None or ma_20 is None:
        reasons.append("TECHNICAL_MA_FIELDS_MISSING")
    return reasons
