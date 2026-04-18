from __future__ import annotations

from typing import Any


def build_session_alerts_payload(*, result: object) -> dict[str, Any]:
    return {
        "trade_date": getattr(result, "manifest").trade_date,
        "run_id": getattr(result, "manifest").run_id,
        "status": getattr(result, "manifest").status.value,
        "summary": {
            "emitted_alert_count": len(getattr(result, "alerts", [])),
            "suppressed_alert_count": len(getattr(result, "suppressed_alerts", [])),
        },
        "items": [alert.to_dict() for alert in getattr(result, "alerts", [])],
    }


def build_session_recommendations_payload(*, result: object) -> dict[str, Any]:
    return {
        "trade_date": getattr(result, "manifest").trade_date,
        "run_id": getattr(result, "manifest").run_id,
        "status": getattr(result, "manifest").status.value,
        "summary": {
            "recommendation_count": len(getattr(result, "recommendations", [])),
        },
        "items": [item.to_dict() for item in getattr(result, "recommendations", [])],
    }


def build_suppressed_alerts_payload(*, result: object) -> dict[str, Any]:
    return {
        "trade_date": getattr(result, "manifest").trade_date,
        "run_id": getattr(result, "manifest").run_id,
        "status": getattr(result, "manifest").status.value,
        "summary": dict(getattr(result, "decision_summary", {})),
        "items": [alert.to_dict() for alert in getattr(result, "suppressed_alerts", [])],
    }


def render_session_alerts_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Session Alerts",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Status: {payload['status']}",
        "",
        "| Symbol | Time | Type | Tier | Score | Message | Reasons |",
        "|---|---|---|---|---:|---|---|",
    ]
    for item in payload["items"]:
        lines.append(
            f"| {item['symbol']} | {item['event_time']} | {item['alert_type']} | {item['alert_tier']} | "
            f"{item['score_total']:.2f} | {item['message']} | {'; '.join(item['reason_codes']) or '-'} |"
        )
    if not payload["items"]:
        lines.append("| - | - | - | - | 0.00 | - | - |")
    lines.append("")
    return "\n".join(lines)


def render_session_recommendations_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Session Recommendations",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Status: {payload['status']}",
        "",
        "| Symbol | Time | Type | Urgency | Confidence | Explanation |",
        "|---|---|---|---|---:|---|",
    ]
    for item in payload["items"]:
        lines.append(
            f"| {item['symbol']} | {item['event_time']} | {item['recommendation_type']} | {item['urgency']} | "
            f"{item['confidence']:.2f} | {item['operator_explanation']} |"
        )
    if not payload["items"]:
        lines.append("| - | - | - | - | 0.00 | - |")
    lines.append("")
    return "\n".join(lines)


def render_suppressed_alerts_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Suppressed Alerts",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Status: {payload['status']}",
        "",
        "| Symbol | Time | Type | Category | Reasons | Message |",
        "|---|---|---|---|---|---|",
    ]
    for item in payload["items"]:
        suppression = item.get("suppression_decision", {})
        lines.append(
            f"| {item['symbol']} | {item['event_time']} | {item['alert_type']} | "
            f"{suppression.get('category', '-')} | {'; '.join(item['reason_codes']) or '-'} | {item['message']} |"
        )
    if not payload["items"]:
        lines.append("| - | - | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def render_decision_summary_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Decision Summary",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Candidate Alerts Before Policy: {payload['candidate_alert_count_before_policy']}",
        f"- Emitted Alerts After Policy: {payload['emitted_alert_count_after_policy']}",
        f"- Suppressed Alerts: {payload['suppressed_alert_count']}",
        f"- Cooldown Suppressed: {payload['cooldown_suppressed_count']}",
        f"- Dedupe Suppressed: {payload['dedupe_suppressed_count']}",
        f"- Source Issue Suppressed: {payload['source_issue_suppressed_count']}",
        f"- Operator Suppressed: {payload['operator_suppressed_count']}",
        f"- Noise Reduction Ratio: {payload['noise_reduction_ratio']:.2f}",
        "",
    ]
    return "\n".join(lines)
