from __future__ import annotations

from auto_stock_pool.config.schema import AlertsConfig


def build_alerts(metrics: dict[str, int], alerts_config: AlertsConfig) -> list[str]:
    alerts: list[str] = []
    provisional = metrics.get("provisional_candidates", 0)
    pending = metrics.get("pending_candidates", 0)
    if provisional < alerts_config.min_candidates_warn:
        alerts.append("candidate_count_below_expectation")
    if provisional > 0 and (pending / provisional) > alerts_config.max_pending_ratio_warn:
        alerts.append("pending_ratio_above_threshold")
    return alerts
