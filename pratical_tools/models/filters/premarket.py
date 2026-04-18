"""Fail-closed filters for premarket selection."""

from __future__ import annotations

from pratical_tools.types import CapitalSnapshot, FinancialSnapshot, SecurityRecord


def validate_candidate_inputs(
    security: SecurityRecord,
    financial: FinancialSnapshot | None,
    capital: CapitalSnapshot | None,
    allowed_boards: list[str],
) -> list[str]:
    """Return hard-filter rejection reasons for a security."""

    reasons: list[str] = []
    if security.board not in allowed_boards:
        reasons.append("BOARD_EXCLUDED")
    if security.is_st:
        reasons.append("ST_EXCLUDED")
    if security.is_suspended:
        reasons.append("SUSPENDED_EXCLUDED")
    if financial is None or financial.is_missing or financial.net_profit_yoy is None:
        reasons.append("FINANCIAL_MISSING_FAIL_CLOSED")
    if capital is None:
        reasons.append("CAPITAL_MISSING_FAIL_CLOSED")
    return reasons
