from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from auto_stock_pool.domain.models import CandidateRecord


@dataclass(slots=True)
class ReviewBundle:
    payload: dict[str, Any]
    markdown: str


def build_review_bundle(
    *,
    result: object,
    pipeline: object,
    base_command: str,
) -> ReviewBundle:
    verification_results = {
        item["symbol"]: item
        for item in getattr(result, "verification_results", [])
    }
    announcement_gate = getattr(pipeline, "last_announcement_gate_summary", {})
    provider_health = getattr(pipeline, "last_provider_health_summary", {})
    items: list[dict[str, Any]] = []

    for candidate in getattr(result, "manual_review_candidates", []):
        items.append(
            _review_row(
                candidate=candidate,
                verification_result=verification_results.get(candidate.symbol),
                announcement_reasons=announcement_gate.get("blocked_symbol_reasons", {}).get(candidate.symbol, []),
                base_command=base_command,
            )
        )

    seen = {item["symbol"] for item in items}
    for candidate in getattr(result, "pending_candidates", []):
        if candidate.symbol in seen:
            continue
        items.append(
            _review_row(
                candidate=candidate,
                verification_result=verification_results.get(candidate.symbol),
                announcement_reasons=[],
                base_command=base_command,
            )
        )
        seen.add(candidate.symbol)

    for symbol, reason_codes in announcement_gate.get("blocked_symbol_reasons", {}).items():
        if symbol in seen:
            continue
        items.append(
            {
                "symbol": symbol,
                "candidate_state": "MANUAL_REVIEW_REQUIRED",
                "reason_codes": sorted(set(reason_codes)),
                "missing_fields": _missing_fields_from_reasons(reason_codes),
                "required_action": "Fix announcement fields and run re-verify.",
                "reverify_command": base_command,
            }
        )
        seen.add(symbol)

    items.sort(key=lambda item: (item["candidate_state"], item["symbol"]))
    queue_hash = _payload_hash({"items": items})
    resolved_states = _resolved_state_map(result)
    payload = {
        "trade_date": getattr(result.manifest, "trade_date"),
        "verification_session_date": getattr(result.manifest, "verification_session_date"),
        "run_id": getattr(result.manifest, "run_id"),
        "status": getattr(result.manifest.status, "value", str(result.manifest.status)),
        "announcement_gate": announcement_gate,
        "provider_health": provider_health,
        "items": items,
        "resolved_states": resolved_states,
        "summary": {
            "manual_review": len(getattr(result, "manual_review_candidates", [])),
            "pending_secondary": len(getattr(result, "pending_candidates", [])),
            "blocked_by_announcement": len(announcement_gate.get("blocked_symbol_reasons", {})),
            "unresolved_total": len(items),
            "queue_hash": queue_hash,
        },
        "reverify_command": base_command,
    }
    return ReviewBundle(payload=payload, markdown=_render_markdown(payload))


def build_transition_payload(
    *,
    current_payload: dict[str, Any],
    previous_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    current_items = list(current_payload.get("items", []))
    previous_items = list((previous_payload or {}).get("items", []))
    current_map = {item["symbol"]: item["candidate_state"] for item in current_items}
    previous_map = {item["symbol"]: item["candidate_state"] for item in previous_items}
    resolved_states = dict(current_payload.get("resolved_states", {}))
    transitions: list[dict[str, Any]] = []

    for symbol in sorted(previous_map):
        from_state = previous_map[symbol]
        to_state = current_map.get(symbol, resolved_states.get(symbol, "RESOLVED"))
        transitions.append(
            {
                "symbol": symbol,
                "from_state": from_state,
                "to_state": to_state,
                "transition_type": _transition_type(from_state, to_state),
            }
        )
    for symbol in sorted(current_map):
        if symbol in previous_map:
            continue
        transitions.append(
            {
                "symbol": symbol,
                "from_state": "NEW",
                "to_state": current_map[symbol],
                "transition_type": "newly_unresolved",
            }
        )

    counts = {
        "resolved_approved": 0,
        "resolved_rejected": 0,
        "still_pending": 0,
        "newly_unresolved": 0,
        "other": 0,
    }
    for row in transitions:
        transition_type = row["transition_type"]
        if transition_type == "resolved_approved":
            counts["resolved_approved"] += 1
        elif transition_type == "resolved_rejected":
            counts["resolved_rejected"] += 1
        elif transition_type in {"still_pending", "still_manual_review"}:
            counts["still_pending"] += 1
        elif transition_type == "newly_unresolved":
            counts["newly_unresolved"] += 1
        else:
            counts["other"] += 1

    current_hash = str(current_payload.get("summary", {}).get("queue_hash", ""))
    previous_hash = str((previous_payload or {}).get("summary", {}).get("queue_hash", ""))
    return {
        "trade_date": current_payload.get("trade_date"),
        "verification_session_date": current_payload.get("verification_session_date"),
        "current_run_id": current_payload.get("run_id"),
        "previous_run_id": (previous_payload or {}).get("run_id"),
        "current_queue_hash": current_hash,
        "previous_queue_hash": previous_hash,
        "idempotent_replay": bool(previous_payload) and current_hash == previous_hash,
        "counts": counts,
        "transitions": transitions,
    }


def _review_row(
    *,
    candidate: CandidateRecord,
    verification_result: dict[str, Any] | None,
    announcement_reasons: list[str],
    base_command: str,
) -> dict[str, Any]:
    reason_codes = sorted(
        set(candidate.risk_flags + announcement_reasons + list((verification_result or {}).get("reason_codes", [])))
    )
    state = getattr(candidate.candidate_state, "value", str(candidate.candidate_state))
    missing_fields = _missing_fields_from_reasons(reason_codes)
    required_action = (
        "Fill verification import fields and run re-verify."
        if state == "PENDING_SECONDARY"
        else "Resolve missing or conflicting fields and run re-verify."
    )
    return {
        "symbol": candidate.symbol,
        "candidate_state": state,
        "reason_codes": reason_codes,
        "missing_fields": missing_fields,
        "required_action": required_action,
        "reverify_command": base_command,
    }


def _missing_fields_from_reasons(reason_codes: list[str]) -> list[str]:
    missing_fields: list[str] = []
    for code in reason_codes:
        if code == "VERIFICATION_RECORD_MISSING":
            missing_fields.append("verification_import")
            continue
        if code.startswith("MISSING_"):
            missing_fields.append(code.removeprefix("MISSING_").lower())
            continue
        if code.startswith("ANNOUNCEMENT_") and code.endswith("_UNRELIABLE"):
            missing_fields.append(code.removeprefix("ANNOUNCEMENT_").removesuffix("_UNRELIABLE").lower())
    return sorted(set(missing_fields))


def _render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Manual Review Queue",
        "",
        f"- Trade Date: {payload['trade_date']}",
        f"- Verification Session Date: {payload['verification_session_date']}",
        f"- Status: {payload['status']}",
        f"- Re-verify: `{payload['reverify_command']}`",
        f"- Queue Hash: `{payload['summary']['queue_hash']}`",
        "",
        "| Symbol | State | Reasons | Missing Fields | Action |",
        "|---|---|---|---|---|",
    ]
    for item in payload["items"]:
        lines.append(
            f"| {item['symbol']} | {item['candidate_state']} | {'; '.join(item['reason_codes']) or '-'} | "
            f"{'; '.join(item['missing_fields']) or '-'} | {item['required_action']} |"
        )
    if not payload["items"]:
        lines.append("| - | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def _transition_type(from_state: str, to_state: str) -> str:
    if to_state in {"RESOLVED", "APPROVED"}:
        if from_state in {"PENDING_SECONDARY", "MANUAL_REVIEW_REQUIRED"}:
            return "resolved_approved"
        return "resolved"
    if to_state == "REJECTED":
        return "resolved_rejected"
    if to_state == "PENDING_SECONDARY":
        return "still_pending"
    if to_state == "MANUAL_REVIEW_REQUIRED":
        return "still_manual_review"
    return "changed"


def _resolved_state_map(result: object) -> dict[str, str]:
    resolved: dict[str, str] = {}
    for candidate in getattr(result, "approved_candidates", []):
        resolved[candidate.symbol] = "APPROVED"
    for row in getattr(result, "rejected_decisions", []):
        symbol = row.get("symbol")
        stage = row.get("stage")
        if not symbol:
            continue
        if stage in {"secondary_gate", "announcement_hard_gate"}:
            resolved[symbol] = "REJECTED"
    return resolved


def _payload_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload or {}, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]
