"""Weighted score combination."""

from __future__ import annotations


def combine_weighted_scores(
    performance_score: float,
    technical_score: float,
    capital_score: float,
    weights: dict[str, float],
) -> float:
    """Combine weighted sub-scores into a single total score."""

    total = (
        performance_score * float(weights.get("performance", 0.0))
        + technical_score * float(weights.get("technical", 0.0))
        + capital_score * float(weights.get("capital", 0.0))
    )
    return round(total, 4)
