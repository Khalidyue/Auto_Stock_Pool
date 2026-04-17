from __future__ import annotations

from auto_stock_pool.config.schema import StrategyConfig
from auto_stock_pool.domain.models import CapitalSnapshot


def score_capital(snapshot: CapitalSnapshot | None, config: StrategyConfig) -> tuple[float, list[str]]:
    if snapshot is None:
        return 0.0, ["CAPITAL_DATA_MISSING"]

    reasons: list[str] = []
    score = 0.0
    if snapshot.volume_ratio is not None:
        if config.capital.volume_ratio_min <= snapshot.volume_ratio <= config.capital.volume_ratio_max:
            score += 40
        if snapshot.volume_ratio > config.capital.volume_ratio_reject_above:
            reasons.append("CAPITAL_VOLUME_RATIO_HARD_REJECT")
    else:
        reasons.append("CAPITAL_VOLUME_RATIO_MISSING")

    if snapshot.turnover_pct is not None:
        turnover_pct = snapshot.turnover_pct * 100 if snapshot.turnover_pct <= 1 else snapshot.turnover_pct
        if config.capital.turnover_pct_min <= turnover_pct <= config.capital.turnover_pct_max:
            score += 30
        else:
            reasons.append("CAPITAL_TURNOVER_OUT_OF_RANGE")
    else:
        reasons.append("CAPITAL_TURNOVER_MISSING")

    if snapshot.net_main_inflow_5d is not None and snapshot.net_main_inflow_5d > 0:
        score += 15
    if snapshot.northbound_net_buy_5d is not None and snapshot.northbound_net_buy_5d > 0:
        score += 15

    return round(score, 4), reasons
