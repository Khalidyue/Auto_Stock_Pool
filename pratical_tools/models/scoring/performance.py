"""Performance scoring for the premarket selector."""

from __future__ import annotations

from pratical_tools.types import FinancialSnapshot


def score_performance_block(financial: FinancialSnapshot, config: dict[str, object]) -> tuple[float, list[str], list[str]]:
    """Score a performance block and return score, selected reasons, and reject reasons."""

    selected: list[str] = []
    rejected: list[str] = []
    minimum_yoy = float(config.get("min_net_profit_yoy", 0.0))
    revenue_bonus_threshold = float(config.get("revenue_yoy_bonus_threshold", 0.0))
    reject_quality_flags = set(config.get("reject_profit_quality_flags", []) or [])

    if financial.is_missing or financial.net_profit_yoy is None:
        rejected.append("NET_PROFIT_YOY_MISSING")
        return 0.0, selected, rejected
    if reject_quality_flags and any(flag in reject_quality_flags for flag in financial.profit_quality_flags):
        rejected.extend(sorted(set(financial.profit_quality_flags).intersection(reject_quality_flags)))
        return 0.0, selected, rejected

    score = 0.0
    if financial.net_profit_yoy < minimum_yoy:
        rejected.append(f"NET_PROFIT_YOY_BELOW_{minimum_yoy:.1f}")
        return 0.0, selected, rejected

    score += 60.0
    selected.append(f"net_profit_yoy={financial.net_profit_yoy:.2f}")
    growth_span = max(float(config.get("net_profit_yoy_full_score", minimum_yoy + 50.0)) - minimum_yoy, 1.0)
    score += min(30.0, max(0.0, ((financial.net_profit_yoy - minimum_yoy) / growth_span) * 30.0))
    if financial.revenue_yoy is None:
        rejected.append("REVENUE_YOY_MISSING")
    else:
        selected.append(f"revenue_yoy={financial.revenue_yoy:.2f}")
        if financial.revenue_yoy >= revenue_bonus_threshold:
            score += 10.0
            selected.append("revenue_growth_bonus")
    return round(min(score, 100.0), 4), selected, rejected
