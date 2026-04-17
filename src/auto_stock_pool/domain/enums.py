from __future__ import annotations

from enum import Enum


class CandidateState(str, Enum):
    SEEDED = "SEEDED"
    PASSED_PRIMARY = "PASSED_PRIMARY"
    PENDING_SECONDARY = "PENDING_SECONDARY"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    MANUAL_REVIEW_REQUIRED = "MANUAL_REVIEW_REQUIRED"
    PAPER_ORDER_QUEUED = "PAPER_ORDER_QUEUED"
    PAPER_ORDER_SKIPPED = "PAPER_ORDER_SKIPPED"


class GateStatus(str, Enum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    PENDING = "PENDING"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class GateType(str, Enum):
    CAPITAL = "CAPITAL"
    TECHNICAL = "TECHNICAL"
    COMBINED = "COMBINED"


class RunStatus(str, Enum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class ExecutionMode(str, Enum):
    PAPER = "paper"
    LIVE = "live"
