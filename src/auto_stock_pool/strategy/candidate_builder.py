from __future__ import annotations

from auto_stock_pool.domain.enums import CandidateState, GateStatus
from auto_stock_pool.domain.models import CandidateRecord


def build_candidate(
    run_id: str,
    trade_date: str,
    symbol: str,
    performance_score: float,
    capital_score: float,
    technical_score: float,
    total_score: float,
    rationale: list[str],
    risk_flags: list[str],
    theme_tags: list[str],
) -> CandidateRecord:
    return CandidateRecord(
        run_id=run_id,
        trade_date=trade_date,
        symbol=symbol,
        score_breakdown={
            "performance": performance_score,
            "capital": capital_score,
            "technical": technical_score,
            "total": total_score,
        },
        rationale=rationale,
        risk_flags=risk_flags,
        candidate_state=CandidateState.PENDING_SECONDARY,
        capital_status=GateStatus.PENDING,
        technical_status=GateStatus.PENDING,
        theme_tags=theme_tags,
    )
