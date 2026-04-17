from __future__ import annotations

from auto_stock_pool.config.schema import StrategyConfig


def combine_scores(
    performance_score: float, capital_score: float, technical_score: float, config: StrategyConfig
) -> float:
    weights = config.scoring.weights
    total = (
        performance_score * weights["performance"]
        + capital_score * weights["capital"]
        + technical_score * weights["technical"]
    )
    return round(total, 4)
