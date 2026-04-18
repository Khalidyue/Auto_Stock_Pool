from __future__ import annotations

from dataclasses import dataclass

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.domain.models import CandidateRecord
from auto_stock_pool.intraday.models import SessionSeed, SessionSeedRecord
from auto_stock_pool.interfaces.storage import FileArtifactStore
from auto_stock_pool.orchestration.pipeline import DailyPipeline, DailyRunResult


@dataclass(slots=True)
class SeedBuildResult:
    session_seed: SessionSeed
    daily_result: DailyRunResult


class DailyPremarketSeedProvider:
    def __init__(self, config: AppConfig, store: FileArtifactStore | None = None) -> None:
        self.config = config
        self.store = store or FileArtifactStore()

    def get_session_seed(self, trade_date: str, verification_session_date: str | None = None) -> SessionSeed:
        return self.build(trade_date, verification_session_date).session_seed

    def build(self, trade_date: str, verification_session_date: str | None = None) -> SeedBuildResult:
        pipeline = DailyPipeline(self.config, store=self.store)
        result = pipeline.run(
            trade_date=trade_date,
            verification_session_date=verification_session_date,
            persist_outputs=False,
        )
        records = self._select_seed_records(result)
        records.sort(key=lambda item: item.static_score, reverse=True)
        if self.config.premarket.max_watchlist_size:
            records = records[: self.config.premarket.max_watchlist_size]
        session_seed = SessionSeed(
            run_id=result.manifest.run_id,
            trade_date=trade_date,
            verification_session_date=verification_session_date,
            seed_source="daily_pipeline",
            symbols=[record.symbol for record in records],
            records=records,
            excluded_symbols=[candidate.symbol for candidate in result.manual_review_candidates],
            provider_health=pipeline.provider_health_summary(),
            summary={
                "watchlist_size": len(records),
                "approved": len(result.approved_candidates),
                "pending": len(result.pending_candidates),
                "manual_review": len(result.manual_review_candidates),
                "degraded": result.manifest.status.value != "SUCCEEDED",
            },
        )
        return SeedBuildResult(session_seed=session_seed, daily_result=result)

    def _select_seed_records(self, result: DailyRunResult) -> list[SessionSeedRecord]:
        records: list[SessionSeedRecord] = []
        if result.manifest.verification_session_date:
            if self.config.premarket.include_approved:
                records.extend(self._candidate_records(result.approved_candidates, self.config.premarket.approved_tier))
            if self.config.premarket.include_pending:
                records.extend(self._candidate_records(result.pending_candidates, self.config.premarket.pending_tier))
            if self.config.premarket.include_manual_review:
                records.extend(self._candidate_records(result.manual_review_candidates, "manual_review"))
            return records
        if self.config.premarket.include_provisional_when_unverified:
            records.extend(self._candidate_records(result.provisional_candidates, self.config.premarket.provisional_tier))
        return records

    def _candidate_records(self, candidates: list[CandidateRecord], tier: str) -> list[SessionSeedRecord]:
        return [
            SessionSeedRecord(
                symbol=candidate.symbol,
                seed_tier=tier,
                candidate_state=candidate.candidate_state.value,
                static_score=float(candidate.score_breakdown.get("total", 0.0)),
                static_score_breakdown=dict(candidate.score_breakdown),
                rationale=list(candidate.rationale),
                risk_flags=list(candidate.risk_flags),
                theme_tags=list(candidate.theme_tags),
                seed_source_refs=[candidate.run_id],
            )
            for candidate in candidates
        ]
