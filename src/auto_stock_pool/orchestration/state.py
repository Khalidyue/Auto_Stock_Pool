from __future__ import annotations

from dataclasses import dataclass, field

from auto_stock_pool.domain.enums import CandidateState


VALID_TRANSITIONS = {
    CandidateState.SEEDED: {CandidateState.PASSED_PRIMARY, CandidateState.REJECTED},
    CandidateState.PASSED_PRIMARY: {CandidateState.PENDING_SECONDARY, CandidateState.REJECTED},
    CandidateState.PENDING_SECONDARY: {
        CandidateState.APPROVED,
        CandidateState.REJECTED,
        CandidateState.MANUAL_REVIEW_REQUIRED,
        CandidateState.EXPIRED,
        CandidateState.PENDING_SECONDARY,
    },
    CandidateState.APPROVED: {CandidateState.PAPER_ORDER_QUEUED},
    CandidateState.PAPER_ORDER_QUEUED: {CandidateState.PAPER_ORDER_SKIPPED},
    CandidateState.REJECTED: set(),
    CandidateState.EXPIRED: set(),
    CandidateState.MANUAL_REVIEW_REQUIRED: set(),
    CandidateState.PAPER_ORDER_SKIPPED: set(),
}


def transition_candidate_state(candidate: object, target: CandidateState) -> None:
    current = getattr(candidate, "candidate_state")
    if target not in VALID_TRANSITIONS[current]:
        raise ValueError(f"Invalid candidate state transition: {current} -> {target}")
    setattr(candidate, "candidate_state", target)


@dataclass(slots=True)
class StageResult:
    name: str
    status: str
    details: dict[str, object] = field(default_factory=dict)
