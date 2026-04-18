"""Capital scoring for the premarket selector."""

from __future__ import annotations

from pratical_tools.types import CapitalSnapshot


def score_capital_block(capital: CapitalSnapshot | None, config: dict[str, object]) -> tuple[float, list[str], list[str]]:
    """Score turnover and volume behavior with low-confidence money flow as bonus only."""

    if capital is None:
        return 0.0, [], ["CAPITAL_SNAPSHOT_MISSING"]

    selected: list[str] = []
    rejected: list[str] = []
    score = 0.0

    volume_ratio_min = float(config.get("volume_ratio_min", 1.0))
    volume_ratio_max = float(config.get("volume_ratio_max", 5.0))
    turnover_min = float(config.get("turnover_rate_min", 1.0))
    turnover_max = float(config.get("turnover_rate_max", 10.0))

    if capital.volume_ratio is not None:
        if capital.volume_ratio >= volume_ratio_min:
            span = max(volume_ratio_max - volume_ratio_min, 0.01)
            score += min(40.0, ((capital.volume_ratio - volume_ratio_min) / span) * 40.0)
            selected.append(f"volume_ratio={capital.volume_ratio:.2f}")
        else:
            rejected.append("VOLUME_RATIO_TOO_LOW")
    else:
        rejected.append("VOLUME_RATIO_MISSING")

    if capital.turnover_rate is not None:
        if turnover_min <= capital.turnover_rate <= turnover_max:
            score += 40.0
            selected.append(f"turnover_rate={capital.turnover_rate:.2f}")
        elif capital.turnover_rate < turnover_min:
            rejected.append("TURNOVER_TOO_LOW")
        else:
            selected.append("TURNOVER_TOO_HIGH_WARNING")
            score += 20.0
    else:
        rejected.append("TURNOVER_MISSING")

    if capital.net_main_inflow_5d is not None and capital.net_main_inflow_5d > 0:
        score += 10.0
        selected.append("main_inflow_bonus")
    if capital.northbound_net_buy_5d is not None and capital.northbound_net_buy_5d > 0:
        score += 10.0
        selected.append("northbound_bonus")
    return round(min(score, 100.0), 4), selected, rejected
