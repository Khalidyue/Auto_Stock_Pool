from __future__ import annotations

from auto_stock_pool.config.schema import StrategyConfig
from auto_stock_pool.domain.models import FundamentalSnapshot


def passes_performance_filter(snapshot: FundamentalSnapshot, config: StrategyConfig) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if snapshot.net_profit_yoy_lower < config.performance.min_net_profit_yoy_lower:
        reasons.append("PERFORMANCE_YOY_BELOW_THRESHOLD")
    if not set(snapshot.growth_reason_tags).intersection(config.performance.allowed_reason_tags):
        reasons.append("PERFORMANCE_REASON_TAG_NOT_ALLOWED")
    if set(snapshot.profit_quality_flags).intersection(config.performance.reject_profit_quality_flags):
        reasons.append("PERFORMANCE_QUALITY_FLAG_REJECTED")
    return not reasons, reasons


def score_performance(snapshot: FundamentalSnapshot) -> float:
    yoy_component = min(snapshot.net_profit_yoy_lower / 1.5, 1.0) * 70
    reason_component = min(len(snapshot.growth_reason_tags), 3) * 8
    confidence_component = snapshot.confidence * 6
    revenue_component = min(snapshot.revenue_trend_score, 1.0) * 16
    return round(yoy_component + reason_component + confidence_component + revenue_component, 4)
