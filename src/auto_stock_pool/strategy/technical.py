from __future__ import annotations

from auto_stock_pool.config.schema import StrategyConfig
from auto_stock_pool.domain.models import TechnicalSnapshot


def score_technical(snapshot: TechnicalSnapshot | None, config: StrategyConfig) -> tuple[float, list[str]]:
    if snapshot is None:
        return 0.0, ["TECHNICAL_DATA_MISSING"]

    reasons: list[str] = []
    score = 0.0
    if snapshot.close_above_ma5:
        score += 20
    else:
        reasons.append("TECHNICAL_CLOSE_BELOW_MA5")
    if snapshot.bull_stack:
        score += 30
    else:
        reasons.append("TECHNICAL_BULL_STACK_MISSING")
    if snapshot.platform_breakout:
        score += 25
    else:
        reasons.append("TECHNICAL_BREAKOUT_MISSING")
    if snapshot.breakout_with_volume:
        score += 15
    elif config.technical.require_breakout_volume_confirmation:
        reasons.append("TECHNICAL_BREAKOUT_VOLUME_CONFIRMATION_MISSING")
    if not snapshot.recent_overextension_flag:
        score += 10
    else:
        reasons.append("TECHNICAL_OVEREXTENDED")

    return round(score, 4), reasons
