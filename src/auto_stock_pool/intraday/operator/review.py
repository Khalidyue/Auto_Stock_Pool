from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.intraday.models import AlertDecision, IntradaySessionResult


SYSTEM_SUPPRESSION_CODES = {
    "SOURCE_HEALTH_SUPPRESSED",
    "INTRADAY_EVENT_STALE",
    "SESSION_SUSPENDED",
    "ALERT_COOLDOWN_ACTIVE",
    "ALERT_DEDUPE_SUPPRESSED",
    "NO_ALERT_CANDIDATE",
}

MISSING_FIELD_CODE_MAP = {
    "PROVIDER_EMPTY": "intraday_event_stream",
    "PROVIDER_FETCH_ERROR": "intraday_event_stream",
    "REPLAY_FALLBACK_USED": "source_confirmation",
    "SOURCE_HEALTH_SUPPRESSED": "source_confirmation",
    "INTRADAY_EVENT_STALE": "fresh_event_timestamp",
    "OUT_OF_ORDER_EVENT": "event_ordering",
    "OUTSIDE_TRADING_SESSION": "event_time",
    "MIDDAY_BREAK_EVENT": "event_time",
    "SESSION_SUSPENDED": "suspension_confirmation",
}

ACTION_TYPE_TO_STATUS = {
    "acknowledge_alert": "ACKNOWLEDGED",
    "suppress_alert": "SUPPRESSED_BY_OPERATOR",
    "close_alert": "CLOSED",
    "escalate_alert": "ESCALATED",
    "reopen_alert": "OPEN",
}


@dataclass(slots=True)
class IntradayOperatorBundle:
    queue_payload: dict[str, Any]
    queue_markdown: str
    alert_payload: dict[str, Any]
    alert_markdown: str
    manual_input_payload: dict[str, Any]
    manual_input_markdown: str
    diff_payload: dict[str, Any]
    diff_markdown: str


def resolve_operator_paths(
    config: AppConfig,
    trade_date: str,
    *,
    action_path: str | None = None,
    manual_event_path: str | None = None,
    manual_override_path: str | None = None,
) -> dict[str, Path]:
    date_slug = trade_date.replace("-", "")

    def _resolve(value: str | None, template: str) -> Path:
        rendered = value or template.format(trade_date=date_slug)
        candidate = Path(rendered)
        return candidate if candidate.is_absolute() else config.base_dir / candidate

    artifact_dir = config.path(config.intraday.operator.operator_artifact_dir)
    return {
        "action_path": _resolve(action_path, config.intraday.operator.actions_path_template),
        "manual_event_path": _resolve(manual_event_path, config.intraday.operator.manual_event_import_path_template),
        "manual_override_path": _resolve(manual_override_path, config.intraday.operator.manual_override_path_template),
        "artifact_dir": artifact_dir,
    }


def load_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def build_operator_action(
    *,
    trade_date: str,
    operator_id: str,
    action_type: str,
    symbol: str,
    event_time: str,
    alert_tier: str,
    reason_codes: list[str],
    source_refs: list[str],
    note: str = "",
    action_ts: str | None = None,
) -> dict[str, Any]:
    if action_type not in ACTION_TYPE_TO_STATUS:
        raise ValueError(f"Unsupported intraday operator action_type: {action_type}")
    if not reason_codes:
        raise ValueError("Intraday operator actions require at least one reason_code.")
    if not source_refs:
        raise ValueError("Intraday operator actions require at least one source_ref.")
    action_ts = action_ts or datetime.now(timezone.utc).isoformat()
    action_id = hashlib.sha256(
        json.dumps(
            {
                "trade_date": trade_date,
                "operator_id": operator_id,
                "action_type": action_type,
                "symbol": symbol,
                "event_time": event_time,
                "alert_tier": alert_tier,
                "action_ts": action_ts,
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:16]
    return {
        "action_id": action_id,
        "trade_date": trade_date,
        "action_ts": action_ts,
        "operator_id": operator_id,
        "action_type": action_type,
        "symbol": symbol,
        "event_time": event_time,
        "alert_tier": alert_tier,
        "target_key": alert_key(symbol=symbol, event_time=event_time, alert_tier=alert_tier),
        "reason_codes": sorted(set(reason_codes)),
        "source_refs": sorted(set(source_refs)),
        "note": note,
    }


def merge_manual_inputs(
    *,
    base_rows: list[dict[str, Any]],
    manual_event_rows: list[dict[str, Any]],
    manual_override_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    merged_rows: list[dict[str, Any]] = [_copy_event_row(row) for row in base_rows]
    manual_import_rows = [_normalize_manual_event_row(row) for row in manual_event_rows]
    override_audit: list[dict[str, Any]] = []
    index = {
        event_identity(row): row
        for row in merged_rows
    }

    applied_override_count = 0
    unresolved_override_count = 0
    for override in sorted(manual_override_rows, key=lambda item: str(item.get("action_ts", ""))):
        identity = event_identity(override)
        patch = dict(override.get("field_patch") or {})
        row = index.get(identity)
        override_id = str(override.get("override_id") or override.get("action_id") or "")
        source_refs = [str(item) for item in override.get("source_refs", [])]
        reason_codes = [str(item) for item in override.get("reason_codes", [])]
        if row is None:
            unresolved_override_count += 1
            override_audit.append(
                {
                    "override_id": override_id,
                    "decision": "unresolved",
                    "symbol": identity[0],
                    "event_time": identity[1],
                    "event_type": identity[2],
                    "reason_codes": sorted(set(reason_codes + ["TARGET_EVENT_NOT_FOUND"])),
                    "source_refs": source_refs,
                }
            )
            continue
        _apply_override_to_row(row, patch=patch, override=override)
        applied_override_count += 1
        override_audit.append(
            {
                "override_id": override_id,
                "decision": "applied",
                "symbol": identity[0],
                "event_time": identity[1],
                "event_type": identity[2],
                "reason_codes": sorted(set(reason_codes)),
                "source_refs": source_refs,
            }
        )

    for row in manual_import_rows:
        merged_rows.append(row)

    merged_rows.sort(
        key=lambda row: (
            str(row.get("event_time", "")),
            str(row.get("symbol", "")),
            str(row.get("event_id", "")),
        )
    )
    merged_hash = hashlib.sha256(
        json.dumps(merged_rows, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    summary = {
        "base_event_count": len(base_rows),
        "manual_event_count": len(manual_import_rows),
        "manual_override_count": len(manual_override_rows),
        "applied_override_count": applied_override_count,
        "unresolved_override_count": unresolved_override_count,
        "override_audit": override_audit,
        "merged_event_count": len(merged_rows),
        "merged_input_hash": merged_hash,
    }
    return merged_rows, summary


def build_intraday_operator_bundle(
    *,
    result: IntradaySessionResult,
    profile_name: str,
    operator_paths: dict[str, Path],
    re_evaluate_command: str,
    record_action_command: str,
    operator_actions: list[dict[str, Any]] | None = None,
    manual_input_summary: dict[str, Any] | None = None,
    baseline_result: IntradaySessionResult | None = None,
) -> IntradayOperatorBundle:
    operator_actions = list(operator_actions or [])
    manual_input_summary = dict(manual_input_summary or {})
    alert_payload = _build_alert_payload(result=result, operator_actions=operator_actions)
    queue_payload = _build_queue_payload(
        result=result,
        operator_paths=operator_paths,
        re_evaluate_command=re_evaluate_command,
        record_action_command=record_action_command,
        alert_rows=alert_payload["items"],
        manual_input_summary=manual_input_summary,
    )
    manual_input_payload = _build_manual_input_payload(
        result=result,
        operator_paths=operator_paths,
        re_evaluate_command=re_evaluate_command,
        manual_input_summary=manual_input_summary,
        operator_actions=operator_actions,
    )
    diff_payload = _build_diff_payload(
        result=result,
        baseline_result=baseline_result,
        operator_actions=operator_actions,
        manual_input_summary=manual_input_summary,
    )
    return IntradayOperatorBundle(
        queue_payload=queue_payload,
        queue_markdown=_render_queue_markdown(queue_payload),
        alert_payload=alert_payload,
        alert_markdown=_render_alert_markdown(alert_payload),
        manual_input_payload=manual_input_payload,
        manual_input_markdown=_render_manual_input_markdown(manual_input_payload),
        diff_payload=diff_payload,
        diff_markdown=_render_diff_markdown(diff_payload),
    )


def alert_key(*, symbol: str, event_time: str, alert_tier: str) -> str:
    return f"{symbol}|{event_time}|{alert_tier}"


def event_identity(row: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(row.get("symbol", "")),
        str(row.get("event_time", "")),
        str(row.get("event_type", "minute_bar")),
    )


def _build_alert_payload(
    *,
    result: IntradaySessionResult,
    operator_actions: list[dict[str, Any]],
) -> dict[str, Any]:
    action_by_key = {
        str(action.get("target_key")): action
        for action in sorted(operator_actions, key=lambda item: str(item.get("action_ts", "")))
    }
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for frame in result.frames:
        alert = frame.alert_decision
        if alert.alert_tier.value == "info" and not alert.reason_codes:
            continue
        key = alert.alert_key
        if key in seen:
            continue
        seen.add(key)
        latest_action = action_by_key.get(key)
        system_status = "EMITTED" if alert.should_emit else "SUPPRESSED_BY_SYSTEM"
        operator_status = _operator_status_for_alert(alert, latest_action)
        items.append(
            {
                "alert_key": key,
                "event_id": alert.event_id,
                "symbol": alert.symbol,
                "event_time": alert.event_time,
                "alert_type": alert.alert_type.value,
                "alert_tier": alert.alert_tier.value,
                "score_total": round(float(alert.score_total), 4),
                "score_snapshot": dict(alert.score_snapshot),
                "message": alert.message,
                "system_status": system_status,
                "system_reason_codes": sorted(set(alert.reason_codes)),
                "suppression_decision": dict(alert.suppression_decision),
                "operator_status": operator_status,
                "operator_action_type": latest_action.get("action_type") if latest_action else "",
                "operator_reason_codes": sorted(set(latest_action.get("reason_codes", []))) if latest_action else [],
                "operator_source_refs": list(latest_action.get("source_refs", [])) if latest_action else [],
                "operator_action_ts": latest_action.get("action_ts") if latest_action else "",
                "operator_note": latest_action.get("note") if latest_action else "",
                "source_refs": list(alert.source_refs),
            }
        )
    status_counts: dict[str, int] = {}
    for row in items:
        status_counts[row["operator_status"]] = status_counts.get(row["operator_status"], 0) + 1
    return {
        "trade_date": result.manifest.trade_date,
        "run_id": result.manifest.run_id,
        "status": result.manifest.status.value,
        "summary": {
            "alerts_total": len(items),
            "emitted_total": sum(1 for row in items if row["system_status"] == "EMITTED"),
            "suppressed_by_system_total": sum(1 for row in items if row["system_status"] == "SUPPRESSED_BY_SYSTEM"),
            "operator_status_counts": status_counts,
        },
        "items": items,
    }


def _build_queue_payload(
    *,
    result: IntradaySessionResult,
    operator_paths: dict[str, Path],
    re_evaluate_command: str,
    record_action_command: str,
    alert_rows: list[dict[str, Any]],
    manual_input_summary: dict[str, Any],
) -> dict[str, Any]:
    provider_symbol_states = (
        result.provider_health.get("intraday_events", {}).get("symbol_states", {})
        if isinstance(result.provider_health, dict)
        else {}
    )
    final_states = dict(result.summary.get("final_states", {}))
    rejected_by_symbol: dict[str, list[str]] = {}
    for row in result.event_audit_rows:
        if row.get("decision") != "rejected":
            continue
        rejected_by_symbol.setdefault(str(row.get("symbol", "")), []).extend(row.get("reason_codes", []))
    alert_rows_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for row in alert_rows:
        alert_rows_by_symbol.setdefault(str(row.get("symbol", "")), []).append(row)

    items: list[dict[str, Any]] = []
    symbols = sorted(set(result.session_seed.symbols) | set(provider_symbol_states) | set(rejected_by_symbol))
    for symbol in symbols:
        provider_payload = provider_symbol_states.get(symbol, {})
        provider_state = str(provider_payload.get("state", "healthy"))
        provider_reason_codes = list(provider_payload.get("reason_codes", []))
        latest_alert = _latest_alert_row(alert_rows_by_symbol.get(symbol, []))
        latest_alert_status = latest_alert.get("operator_status", "") if latest_alert else ""
        latest_signal_state = final_states.get(symbol, "UNOBSERVED")
        reason_codes = sorted(
            set(provider_reason_codes)
            | set(rejected_by_symbol.get(symbol, []))
            | set(latest_alert.get("system_reason_codes", []) if latest_alert else [])
        )
        if symbol in result.summary.get("source_issue_symbols", []):
            reason_codes.append("SOURCE_HEALTH_DEGRADED")
        reason_codes = sorted(set(reason_codes))
        queue_state = _queue_state_for_symbol(
            provider_state=provider_state,
            latest_alert=latest_alert,
            latest_signal_state=latest_signal_state,
            reason_codes=reason_codes,
        )
        if queue_state == "CLEAR":
            continue
        missing_fields = _missing_fields_from_reason_codes(reason_codes)
        items.append(
            {
                "symbol": symbol,
                "queue_state": queue_state,
                "provider_state": provider_state,
                "latest_signal_state": latest_signal_state,
                "latest_alert_status": latest_alert_status or "NONE",
                "reason_codes": reason_codes,
                "missing_fields": missing_fields,
                "required_action": _required_action_text(missing_fields, queue_state),
                "manual_event_import_path": _normalized(operator_paths["manual_event_path"]),
                "manual_override_path": _normalized(operator_paths["manual_override_path"]),
                "operator_actions_path": _normalized(operator_paths["action_path"]),
                "re_evaluate_command": re_evaluate_command,
                "record_action_command": record_action_command,
            }
        )
    queue_hash = hashlib.sha256(
        json.dumps(items, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    return {
        "trade_date": result.manifest.trade_date,
        "run_id": result.manifest.run_id,
        "status": result.manifest.status.value,
        "summary": {
            "queue_size": len(items),
            "queue_hash": queue_hash,
            "manual_event_count": int(manual_input_summary.get("manual_event_count", 0)),
            "manual_override_count": int(manual_input_summary.get("manual_override_count", 0)),
            "unresolved_override_count": int(manual_input_summary.get("unresolved_override_count", 0)),
        },
        "items": items,
    }


def _build_manual_input_payload(
    *,
    result: IntradaySessionResult,
    operator_paths: dict[str, Path],
    re_evaluate_command: str,
    manual_input_summary: dict[str, Any],
    operator_actions: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "trade_date": result.manifest.trade_date,
        "run_id": result.manifest.run_id,
        "status": result.manifest.status.value,
        "paths": {
            "manual_event_import_path": _normalized(operator_paths["manual_event_path"]),
            "manual_override_path": _normalized(operator_paths["manual_override_path"]),
            "operator_actions_path": _normalized(operator_paths["action_path"]),
        },
        "summary": {
            "manual_event_count": int(manual_input_summary.get("manual_event_count", 0)),
            "manual_override_count": int(manual_input_summary.get("manual_override_count", 0)),
            "applied_override_count": int(manual_input_summary.get("applied_override_count", 0)),
            "unresolved_override_count": int(manual_input_summary.get("unresolved_override_count", 0)),
            "operator_action_count": len(operator_actions),
            "merged_input_hash": manual_input_summary.get("merged_input_hash", ""),
            "re_evaluate_command": re_evaluate_command,
        },
        "override_audit": list(manual_input_summary.get("override_audit", [])),
    }


def _build_diff_payload(
    *,
    result: IntradaySessionResult,
    baseline_result: IntradaySessionResult | None,
    operator_actions: list[dict[str, Any]],
    manual_input_summary: dict[str, Any],
) -> dict[str, Any]:
    baseline_states = dict((baseline_result.summary if baseline_result else result.summary).get("final_states", {}))
    current_states = dict(result.summary.get("final_states", {}))
    state_changes: list[dict[str, Any]] = []
    for symbol in sorted(set(baseline_states) | set(current_states)):
        before = baseline_states.get(symbol, "UNOBSERVED")
        after = current_states.get(symbol, "UNOBSERVED")
        if before != after:
            state_changes.append({"symbol": symbol, "before": before, "after": after})
    before_alerts = _emitted_alert_keys(baseline_result.alerts if baseline_result else result.alerts)
    after_alerts = _emitted_alert_keys(result.alerts)
    manual_change_present = any(
        int(manual_input_summary.get(key, 0)) > 0
        for key in ("manual_event_count", "manual_override_count", "applied_override_count", "unresolved_override_count")
    ) or bool(operator_actions)
    return {
        "trade_date": result.manifest.trade_date,
        "baseline_run_id": baseline_result.manifest.run_id if baseline_result else result.manifest.run_id,
        "current_run_id": result.manifest.run_id,
        "baseline_fingerprint": (baseline_result.summary if baseline_result else result.summary).get("result_fingerprint", ""),
        "current_fingerprint": result.summary.get("result_fingerprint", ""),
        "manual_event_count": int(manual_input_summary.get("manual_event_count", 0)),
        "manual_override_count": int(manual_input_summary.get("manual_override_count", 0)),
        "operator_action_count": len(operator_actions),
        "state_changes": state_changes,
        "new_alerts": sorted(after_alerts - before_alerts),
        "closed_alerts": sorted(before_alerts - after_alerts),
        "summary": {
            "state_change_count": len(state_changes),
            "new_alert_count": len(after_alerts - before_alerts),
            "closed_alert_count": len(before_alerts - after_alerts),
            "changed": bool(state_changes or before_alerts != after_alerts or manual_change_present),
        },
    }


def _operator_status_for_alert(alert: AlertDecision, action: dict[str, Any] | None) -> str:
    if action:
        return ACTION_TYPE_TO_STATUS.get(str(action.get("action_type")), "OPEN")
    if not alert.should_emit or SYSTEM_SUPPRESSION_CODES.intersection(alert.reason_codes):
        return "SUPPRESSED_BY_SYSTEM"
    return "OPEN"


def _latest_alert_row(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    return sorted(rows, key=lambda item: str(item.get("event_time", "")))[-1]


def _queue_state_for_symbol(
    *,
    provider_state: str,
    latest_alert: dict[str, Any],
    latest_signal_state: str,
    reason_codes: list[str],
) -> str:
    if provider_state in {"unavailable", "conflicting"}:
        return "MANUAL_REVIEW_REQUIRED"
    if latest_alert and latest_alert.get("operator_status") in {"SUPPRESSED_BY_OPERATOR", "ESCALATED", "ACKNOWLEDGED"}:
        return "OPERATOR_TRACKED"
    if latest_alert and latest_alert.get("system_status") == "SUPPRESSED_BY_SYSTEM":
        return "SUPPRESSED"
    if provider_state == "degraded" or "SOURCE_HEALTH_DEGRADED" in reason_codes:
        return "DOWNGRADED"
    if latest_signal_state == "UNOBSERVED" or not latest_signal_state:
        return "PENDING_INPUT"
    if reason_codes:
        return "PENDING_INPUT"
    return "CLEAR"


def _missing_fields_from_reason_codes(reason_codes: list[str]) -> list[str]:
    fields = [MISSING_FIELD_CODE_MAP[code] for code in reason_codes if code in MISSING_FIELD_CODE_MAP]
    return sorted(set(fields))


def _required_action_text(missing_fields: list[str], queue_state: str) -> str:
    if queue_state == "MANUAL_REVIEW_REQUIRED":
        return "Resolve source conflict or missing minute data, then run re-evaluate-intraday."
    if missing_fields:
        return f"Fill {', '.join(missing_fields)} via manual import/override, then run re-evaluate-intraday."
    if queue_state == "SUPPRESSED":
        return "Confirm suppressed alert and record acknowledge/suppress/escalate action."
    if queue_state == "DOWNGRADED":
        return "Review provider health and refresh intraday event inputs."
    return "Re-evaluate intraday session after operator review."


def _copy_event_row(row: dict[str, Any]) -> dict[str, Any]:
    copied = dict(row)
    copied["source_refs"] = list(row.get("source_refs", []))
    copied["attributes"] = dict(row.get("attributes", {}))
    return copied


def _normalize_manual_event_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = _copy_event_row(row)
    normalized.setdefault("event_type", "minute_bar")
    normalized.setdefault("source", "manual_intraday_import")
    normalized["source_refs"] = sorted(set(str(item) for item in normalized.get("source_refs", [])))
    attributes = dict(normalized.get("attributes", {}))
    reason_codes = sorted(set(attributes.get("reason_codes", []) + list(row.get("reason_codes", []))))
    if reason_codes:
        attributes["reason_codes"] = reason_codes
    if row.get("operator_id"):
        attributes["operator_id"] = row["operator_id"]
    if row.get("action_ts"):
        attributes["manual_input_ts"] = row["action_ts"]
    normalized["attributes"] = attributes
    return normalized


def _apply_override_to_row(row: dict[str, Any], *, patch: dict[str, Any], override: dict[str, Any]) -> None:
    for key, value in patch.items():
        if key == "attributes" and isinstance(value, dict):
            attributes = dict(row.get("attributes", {}))
            attributes.update(value)
            row["attributes"] = attributes
            continue
        row[key] = value
    row["source_refs"] = sorted(
        set(
            [str(item) for item in row.get("source_refs", [])]
            + [str(item) for item in override.get("source_refs", [])]
            + [f"manual_override:{override.get('override_id') or override.get('action_id') or ''}"]
        )
    )
    attributes = dict(row.get("attributes", {}))
    attributes["reason_codes"] = sorted(
        set(attributes.get("reason_codes", []) + list(override.get("reason_codes", [])))
    )
    attributes.setdefault("manual_override_ids", [])
    override_id = str(override.get("override_id") or override.get("action_id") or "")
    if override_id:
        attributes["manual_override_ids"] = sorted(set(attributes["manual_override_ids"] + [override_id]))
    if override.get("action_ts"):
        attributes["last_manual_override_ts"] = override["action_ts"]
    row["attributes"] = attributes


def _emitted_alert_keys(alerts: list[AlertDecision]) -> set[str]:
    return {
        alert_key(symbol=alert.symbol, event_time=alert.event_time, alert_tier=alert.alert_tier.value)
        for alert in alerts
        if alert.should_emit
    }


def _render_queue_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Intraday Operator Queue",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Status: {payload['status']}",
        f"- Queue Size: {payload['summary']['queue_size']}",
        f"- Queue Hash: `{payload['summary']['queue_hash']}`",
        "",
        "| Symbol | Queue State | Provider | Signal | Alert Status | Missing Fields | Reasons | Action |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for item in payload["items"]:
        lines.append(
            f"| {item['symbol']} | {item['queue_state']} | {item['provider_state']} | {item['latest_signal_state']} | "
            f"{item['latest_alert_status']} | {'; '.join(item['missing_fields']) or '-'} | "
            f"{'; '.join(item['reason_codes']) or '-'} | {item['required_action']} |"
        )
    if not payload["items"]:
        lines.append("| - | CLEAR | healthy | - | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def _render_alert_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Intraday Alert Status",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Status: {payload['status']}",
        "",
        "| Symbol | Time | Tier | System | Operator | Reasons | Note |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in payload["items"]:
        reasons = sorted(set(item["system_reason_codes"] + item["operator_reason_codes"]))
        lines.append(
            f"| {item['symbol']} | {item['event_time']} | {item['alert_tier']} | {item['system_status']} | "
            f"{item['operator_status']} | {'; '.join(reasons) or '-'} | {item['operator_note'] or '-'} |"
        )
    if not payload["items"]:
        lines.append("| - | - | - | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def _render_manual_input_markdown(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    lines = [
        "# Intraday Manual Input Summary",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Run ID: {payload['run_id']}",
        f"- Status: {payload['status']}",
        f"- Manual Event Count: {summary['manual_event_count']}",
        f"- Manual Override Count: {summary['manual_override_count']}",
        f"- Applied Override Count: {summary['applied_override_count']}",
        f"- Unresolved Override Count: {summary['unresolved_override_count']}",
        f"- Operator Action Count: {summary['operator_action_count']}",
        f"- Merged Input Hash: `{summary['merged_input_hash']}`",
        f"- Re-evaluate: `{summary['re_evaluate_command']}`",
        "",
        "## Paths",
        "",
        f"- manual_event_import_path: `{payload['paths']['manual_event_import_path']}`",
        f"- manual_override_path: `{payload['paths']['manual_override_path']}`",
        f"- operator_actions_path: `{payload['paths']['operator_actions_path']}`",
        "",
        "| Override ID | Decision | Symbol | Event Time | Reasons |",
        "|---|---|---|---|---|",
    ]
    for row in payload["override_audit"]:
        lines.append(
            f"| {row.get('override_id') or '-'} | {row.get('decision')} | {row.get('symbol')} | "
            f"{row.get('event_time')} | {'; '.join(row.get('reason_codes', [])) or '-'} |"
        )
    if not payload["override_audit"]:
        lines.append("| - | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def _render_diff_markdown(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    lines = [
        "# Intraday Manual Re-evaluation Diff",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Baseline Run ID: {payload['baseline_run_id']}",
        f"- Current Run ID: {payload['current_run_id']}",
        f"- Baseline Fingerprint: `{payload['baseline_fingerprint']}`",
        f"- Current Fingerprint: `{payload['current_fingerprint']}`",
        f"- Manual Event Count: {payload['manual_event_count']}",
        f"- Manual Override Count: {payload['manual_override_count']}",
        f"- Operator Action Count: {payload['operator_action_count']}",
        f"- Changed: {summary['changed']}",
        "",
        "## State Changes",
        "",
        "| Symbol | Before | After |",
        "|---|---|---|",
    ]
    for row in payload["state_changes"]:
        lines.append(f"| {row['symbol']} | {row['before']} | {row['after']} |")
    if not payload["state_changes"]:
        lines.append("| - | - | - |")
    lines.extend(
        [
            "",
            "## Alert Changes",
            "",
            f"- New Alerts: {', '.join(payload['new_alerts']) or '-'}",
            f"- Closed Alerts: {', '.join(payload['closed_alerts']) or '-'}",
            "",
        ]
    )
    return "\n".join(lines)


def _normalized(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/")
