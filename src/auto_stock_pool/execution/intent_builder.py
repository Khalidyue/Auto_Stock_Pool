from __future__ import annotations

from auto_stock_pool.config.schema import ExecutionConfig
from auto_stock_pool.domain.enums import CandidateState, ExecutionMode
from auto_stock_pool.domain.models import CandidateRecord, PaperOrderIntent


def ensure_paper_execution_only(config: ExecutionConfig) -> None:
    if config.mode != ExecutionMode.PAPER.value:
        raise ValueError("Only paper execution mode is allowed.")
    if config.enable_live_trading:
        raise ValueError("Live trading must remain disabled.")


def build_order_intents(candidates: list[CandidateRecord], execution: ExecutionConfig) -> list[PaperOrderIntent]:
    ensure_paper_execution_only(execution)
    intents: list[PaperOrderIntent] = []
    for candidate in candidates:
        if candidate.candidate_state != CandidateState.APPROVED:
            continue
        intents.append(
            PaperOrderIntent(
                run_id=candidate.run_id,
                trade_date=candidate.trade_date,
                symbol=candidate.symbol,
                side="buy",
                intent_type="candidate_entry",
                sizing_rule_id=execution.default_sizing_rule_id,
                price_reference=execution.default_price_reference,
                mode=execution.mode,
                status="queued",
                broker_adapter=execution.broker_adapter,
                reason="approved_candidate",
            )
        )
    return intents
