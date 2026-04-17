from __future__ import annotations

from dataclasses import dataclass, field

from auto_stock_pool.config.schema import StrategyConfig
from auto_stock_pool.domain.enums import CandidateState, GateStatus, GateType
from auto_stock_pool.domain.models import CandidateRecord, SecondaryVerificationRecord, VerificationResult
from auto_stock_pool.gate.checklist import evaluate_capital_gate, evaluate_technical_gate, missing_critical_fields
from auto_stock_pool.orchestration.state import transition_candidate_state


@dataclass(slots=True)
class GateRunResult:
    approved: list[CandidateRecord] = field(default_factory=list)
    rejected: list[CandidateRecord] = field(default_factory=list)
    pending: list[CandidateRecord] = field(default_factory=list)
    manual_review: list[CandidateRecord] = field(default_factory=list)
    verification_results: list[VerificationResult] = field(default_factory=list)


class SecondaryGateVerifier:
    def __init__(self, config: StrategyConfig) -> None:
        self.config = config

    def run(
        self,
        candidates: list[CandidateRecord],
        verification_records: list[SecondaryVerificationRecord],
    ) -> GateRunResult:
        verification_map = {record.instrument_id: record for record in verification_records}
        result = GateRunResult()

        for candidate in candidates:
            record = verification_map.get(candidate.symbol)
            if record is None:
                transition_candidate_state(candidate, CandidateState.PENDING_SECONDARY)
                result.pending.append(candidate)
                result.verification_results.append(
                    VerificationResult(
                        run_id=candidate.run_id,
                        symbol=candidate.symbol,
                        gate_type=GateType.COMBINED,
                        status=GateStatus.PENDING,
                        checked_fields=[],
                        source_bundle=[],
                        reason="verification_missing",
                        reason_codes=["VERIFICATION_RECORD_MISSING"],
                    )
                )
                continue

            missing = missing_critical_fields(record.verified_fields)
            if record.status == "manual_review" or missing:
                transition_candidate_state(candidate, CandidateState.MANUAL_REVIEW_REQUIRED)
                candidate.capital_status = GateStatus.MANUAL_REVIEW
                candidate.technical_status = GateStatus.MANUAL_REVIEW
                result.manual_review.append(candidate)
                result.verification_results.append(
                    VerificationResult(
                        run_id=candidate.run_id,
                        symbol=candidate.symbol,
                        gate_type=GateType.COMBINED,
                        status=GateStatus.MANUAL_REVIEW,
                        checked_fields=sorted(record.verified_fields.keys()),
                        source_bundle=[record.verification_source_group],
                        reason="verification_incomplete_or_manual",
                        reason_codes=sorted(set(record.reason_codes + [f"MISSING_{field.upper()}" for field in missing])),
                    )
                )
                continue

            capital_reasons = evaluate_capital_gate(record.verified_fields, self.config)
            technical_reasons = evaluate_technical_gate(record.verified_fields, self.config)
            all_reasons = capital_reasons + technical_reasons
            if all_reasons:
                transition_candidate_state(candidate, CandidateState.REJECTED)
                candidate.capital_status = GateStatus.FAILED if capital_reasons else GateStatus.PASSED
                candidate.technical_status = GateStatus.FAILED if technical_reasons else GateStatus.PASSED
                candidate.risk_flags.extend(all_reasons)
                result.rejected.append(candidate)
                result.verification_results.append(
                    VerificationResult(
                        run_id=candidate.run_id,
                        symbol=candidate.symbol,
                        gate_type=GateType.COMBINED,
                        status=GateStatus.FAILED,
                        checked_fields=sorted(record.verified_fields.keys()),
                        source_bundle=[record.verification_source_group],
                        reason="gate_failed",
                        reason_codes=all_reasons,
                    )
                )
                continue

            transition_candidate_state(candidate, CandidateState.APPROVED)
            candidate.capital_status = GateStatus.PASSED
            candidate.technical_status = GateStatus.PASSED
            result.approved.append(candidate)
            result.verification_results.append(
                VerificationResult(
                    run_id=candidate.run_id,
                    symbol=candidate.symbol,
                    gate_type=GateType.COMBINED,
                    status=GateStatus.PASSED,
                    checked_fields=sorted(record.verified_fields.keys()),
                    source_bundle=[record.verification_source_group],
                    reason="gate_passed",
                    reason_codes=[],
                )
            )

        return result
