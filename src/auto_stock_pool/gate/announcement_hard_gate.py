from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


REPORT_PERIOD_PATTERN = re.compile(r"^\d{4}(Q[1-4]|H[12]|FY)$")

# Strategy only trusts announcement types that can be mapped to performance semantics.
ANNOUNCEMENT_TYPE_SEMANTICS = {
    "earnings_forecast": "performance",
    "earnings_preannouncement": "performance",
    "earnings_express": "performance",
    "quarterly_report": "performance",
    "semiannual_report": "performance",
    "annual_report": "performance",
    "performance_briefing": "performance",
}


@dataclass(slots=True)
class AnnouncementGateDecision:
    trusted_rows: list[dict[str, Any]] = field(default_factory=list)
    block_all: bool = False
    block_all_reason_codes: list[str] = field(default_factory=list)
    blocked_symbol_reasons: dict[str, list[str]] = field(default_factory=dict)
    source_row_count: int = 0

    def reasons_for_symbol(self, symbol: str) -> list[str]:
        return self.blocked_symbol_reasons.get(symbol, [])


class AnnouncementHardGate:
    def evaluate(
        self,
        announcement_rows: list[dict[str, Any]],
        *,
        symbols: list[str],
        trade_date: str,
    ) -> AnnouncementGateDecision:
        decision = AnnouncementGateDecision(source_row_count=len(announcement_rows))
        if not announcement_rows:
            return self._block_all(
                decision,
                symbols=symbols,
                reason_codes=["ANNOUNCEMENTS_PROVIDER_EMPTY"],
            )

        symbol_reasons: dict[str, set[str]] = defaultdict(set)
        trusted_rows: list[dict[str, Any]] = []
        period_groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
        block_all_reasons: set[str] = set()

        for row in announcement_rows:
            symbol = str(row.get("symbol", "")).strip()
            if not symbol:
                block_all_reasons.add("ANNOUNCEMENT_SYMBOL_MISSING")
                continue

            row_reasons: list[str] = []
            publish_ts = str(row.get("publish_ts", "")).strip()
            report_period = str(row.get("report_period", "")).strip().upper()
            effective_trade_date = str(row.get("effective_trade_date", "")).strip()
            announcement_type = str(row.get("announcement_type", "")).strip().lower()

            if not _is_valid_timestamp(publish_ts):
                row_reasons.append("ANNOUNCEMENT_PUBLISH_TS_UNRELIABLE")
            if not REPORT_PERIOD_PATTERN.match(report_period):
                row_reasons.append("ANNOUNCEMENT_REPORT_PERIOD_UNRELIABLE")
            if not _is_valid_iso_date(effective_trade_date):
                row_reasons.append("ANNOUNCEMENT_EFFECTIVE_TRADE_DATE_UNRELIABLE")
            if announcement_type not in ANNOUNCEMENT_TYPE_SEMANTICS:
                row_reasons.append("ANNOUNCEMENT_TYPE_UNMAPPABLE")

            if _is_valid_timestamp(publish_ts) and _is_valid_iso_date(effective_trade_date):
                publish_date = publish_ts[:10]
                if effective_trade_date < publish_date:
                    row_reasons.append("ANNOUNCEMENT_EFFECTIVE_DATE_BEFORE_PUBLISH_TS")
                if effective_trade_date < trade_date:
                    row_reasons.append("ANNOUNCEMENT_EFFECTIVE_DATE_STALE")

            if row_reasons:
                symbol_reasons[symbol].update(row_reasons)
                continue

            trusted_rows.append(row)
            period_groups[(symbol, report_period)].append(
                {
                    "effective_trade_date": effective_trade_date,
                    "semantic": ANNOUNCEMENT_TYPE_SEMANTICS[announcement_type],
                }
            )

        for (symbol, _period), records in period_groups.items():
            effective_dates = {item["effective_trade_date"] for item in records}
            semantics = {item["semantic"] for item in records}
            if len(effective_dates) > 1:
                symbol_reasons[symbol].add("ANNOUNCEMENT_CONFLICTING_EFFECTIVE_TRADE_DATE")
            if len(semantics) > 1:
                symbol_reasons[symbol].add("ANNOUNCEMENT_CONFLICTING_TYPE_SEMANTICS")

        if block_all_reasons:
            return self._block_all(
                decision,
                symbols=symbols,
                reason_codes=sorted(block_all_reasons),
            )

        if not trusted_rows:
            return self._block_all(
                decision,
                symbols=symbols,
                reason_codes=["ANNOUNCEMENTS_NO_TRUSTED_RECORDS"],
            )

        blocked_symbols = set(symbol_reasons)
        trusted_rows = [row for row in trusted_rows if str(row.get("symbol", "")).strip() not in blocked_symbols]
        if not trusted_rows:
            return self._block_all(
                decision,
                symbols=symbols,
                reason_codes=["ANNOUNCEMENTS_NO_TRUSTED_RECORDS"],
            )

        decision.trusted_rows = trusted_rows
        decision.blocked_symbol_reasons = {
            symbol: sorted(codes)
            for symbol, codes in symbol_reasons.items()
            if codes
        }
        return decision

    def _block_all(
        self,
        decision: AnnouncementGateDecision,
        *,
        symbols: list[str],
        reason_codes: list[str],
    ) -> AnnouncementGateDecision:
        decision.block_all = True
        decision.block_all_reason_codes = sorted(set(reason_codes))
        decision.trusted_rows = []
        decision.blocked_symbol_reasons = {
            symbol: list(decision.block_all_reason_codes)
            for symbol in symbols
        }
        return decision


def _is_valid_iso_date(value: str) -> bool:
    if not value:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _is_valid_timestamp(value: str) -> bool:
    if not value:
        return False
    normalized = value.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(normalized)
    except ValueError:
        return False
    return True

