from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any


_DATE_SLUG_RE = re.compile(r"(\d{8})")
_INTRADAY_JOBS = {"run-intraday-session", "replay-session", "re-evaluate-intraday"}
_TRADE_DATE_JOBS = _INTRADAY_JOBS | {"build-premarket-seed", "run-daily", "re-verify"}


@dataclass(slots=True)
class DashboardContext:
    base_dir: Path
    profile: str
    trade_date: str
    verification_session_date: str | None = None
    event_source: str = "replay"

    def as_dict(self) -> dict[str, Any]:
        return {
            "base_dir": str(self.base_dir.resolve()).replace("\\", "/"),
            "profile": self.profile,
            "trade_date": self.trade_date,
            "verification_session_date": self.verification_session_date or "",
            "event_source": self.event_source,
        }


def discover_profiles(base_dir: str | Path) -> list[str]:
    profiles_dir = Path(base_dir) / "configs" / "profiles"
    profiles = sorted(path.stem for path in profiles_dir.glob("*.yaml"))
    if "dev" in profiles:
        profiles.remove("dev")
        profiles.insert(0, "dev")
    return profiles or ["dev"]


def resolve_default_context(
    *,
    base_dir: str | Path,
    profile: str | None = None,
    trade_date: str | None = None,
    verification_session_date: str | None = None,
    event_source: str | None = None,
) -> DashboardContext:
    base_path = Path(base_dir).resolve()
    resolved_trade_date = trade_date or _latest_trade_date_from_registry(base_path) or _latest_trade_date_from_seed(base_path)
    if not resolved_trade_date:
        resolved_trade_date = date.today().isoformat()
    resolved_verification = (
        verification_session_date
        or _latest_verification_date_from_registry(base_path, resolved_trade_date)
        or _verification_date_from_seed(base_path, resolved_trade_date)
    )
    profiles = discover_profiles(base_path)
    resolved_profile = profile or (profiles[0] if profiles else "dev")
    return DashboardContext(
        base_dir=base_path,
        profile=resolved_profile,
        trade_date=resolved_trade_date,
        verification_session_date=resolved_verification,
        event_source=event_source or "replay",
    )


def derive_context_from_args(default_context: DashboardContext, args: dict[str, Any]) -> DashboardContext:
    base_dir_value = str(args.get("base_dir") or default_context.base_dir)
    return resolve_default_context(
        base_dir=base_dir_value,
        profile=str(args.get("profile") or default_context.profile),
        trade_date=_normalize_optional_str(args.get("trade_date")) or default_context.trade_date,
        verification_session_date=_normalize_optional_str(args.get("verification_session_date"))
        or default_context.verification_session_date,
        event_source=_normalize_optional_str(args.get("event_source")) or default_context.event_source,
    )


def _normalize_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _latest_trade_date_from_seed(base_dir: Path) -> str | None:
    candidates_dir = base_dir / "runtime" / "candidates"
    slugs = []
    for path in candidates_dir.glob("session_seed_*.json"):
        match = _DATE_SLUG_RE.search(path.name)
        if match:
            slugs.append(match.group(1))
    if not slugs:
        return None
    return _slug_to_trade_date(sorted(slugs)[-1])


def _verification_date_from_seed(base_dir: Path, trade_date: str) -> str | None:
    seed_path = base_dir / "runtime" / "candidates" / f"session_seed_{trade_date.replace('-', '')}.json"
    payload = _read_json(seed_path)
    if isinstance(payload, dict):
        value = payload.get("verification_session_date")
        if isinstance(value, str) and value:
            return value
    return None


def _latest_trade_date_from_registry(base_dir: Path) -> str | None:
    entries = _load_registry_entries(base_dir)
    dated_entries = [
        entry
        for entry in entries
        if entry.get("job_name") in _TRADE_DATE_JOBS and isinstance(entry.get("metadata"), dict) and entry["metadata"].get("trade_date")
    ]
    if not dated_entries:
        return None
    dated_entries.sort(key=lambda item: str(item.get("completed_at") or item.get("started_at") or ""), reverse=True)
    return str(dated_entries[0]["metadata"]["trade_date"])


def _latest_verification_date_from_registry(base_dir: Path, trade_date: str) -> str | None:
    entries = _load_registry_entries(base_dir)
    matching = [
        entry
        for entry in entries
        if entry.get("job_name") in _TRADE_DATE_JOBS
        and isinstance(entry.get("metadata"), dict)
        and entry["metadata"].get("trade_date") == trade_date
        and entry["metadata"].get("verification_session_date")
    ]
    if not matching:
        return None
    matching.sort(key=lambda item: str(item.get("completed_at") or item.get("started_at") or ""), reverse=True)
    return str(matching[0]["metadata"]["verification_session_date"])


def _load_registry_entries(base_dir: Path) -> list[dict[str, Any]]:
    payload = _read_json(base_dir / "runtime" / "manifests" / "run_registry.json")
    return payload if isinstance(payload, list) else []


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _slug_to_trade_date(value: str) -> str:
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}"
