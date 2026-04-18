from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.data_ingest.local_file import (
    LocalAnnouncementProvider,
    LocalCapitalFlowProvider,
    LocalFinancialProvider,
    LocalMarketDataProvider,
    LocalNorthboundProvider,
    LocalTradingCalendarProvider,
    LocalUniverseProvider,
    LocalVerificationImportProvider,
)
from auto_stock_pool.domain.enums import CandidateState, GateStatus, RunStatus
from auto_stock_pool.domain.models import CandidateRecord, DecisionRecord, RunManifest
from auto_stock_pool.execution.intent_builder import build_order_intents
from auto_stock_pool.execution.mock_broker import MockBrokerAdapter
from auto_stock_pool.features.builders import build_technical_snapshots, merge_capital_and_northbound
from auto_stock_pool.gate.announcement_hard_gate import AnnouncementHardGate
from auto_stock_pool.gate.verifier import SecondaryGateVerifier
from auto_stock_pool.interfaces.storage import FileArtifactStore
from auto_stock_pool.normalize.canonical import (
    normalize_announcements,
    normalize_capital,
    normalize_fundamentals,
    normalize_market,
    normalize_security_master,
    normalize_verifications,
)
from auto_stock_pool.observability.alerts import build_alerts
from auto_stock_pool.observability.logging import AuditLogger
from auto_stock_pool.observability.metrics import RunMetrics
from auto_stock_pool.orchestration.state import StageResult, transition_candidate_state
from auto_stock_pool.strategy.engine import PrimaryStrategyEngine


@dataclass(slots=True)
class DailyRunResult:
    manifest: RunManifest
    provisional_candidates: list[CandidateRecord] = field(default_factory=list)
    approved_candidates: list[CandidateRecord] = field(default_factory=list)
    pending_candidates: list[CandidateRecord] = field(default_factory=list)
    manual_review_candidates: list[CandidateRecord] = field(default_factory=list)
    order_intents: list[dict[str, Any]] = field(default_factory=list)
    broker_receipts: list[dict[str, Any]] = field(default_factory=list)
    decisions: list[DecisionRecord] = field(default_factory=list)
    rejected_decisions: list[dict[str, Any]] = field(default_factory=list)
    verification_results: list[dict[str, Any]] = field(default_factory=list)


class DailyPipeline:
    def __init__(self, config: AppConfig, store: FileArtifactStore | None = None) -> None:
        self.config = config
        self.store = store or FileArtifactStore()
        self.calendar_provider = LocalTradingCalendarProvider(config)
        self.universe_provider = LocalUniverseProvider(config)
        self.announcement_provider = LocalAnnouncementProvider(config)
        self.financial_provider = LocalFinancialProvider(config)
        self.market_provider = LocalMarketDataProvider(config)
        self.capital_provider = LocalCapitalFlowProvider(config)
        self.northbound_provider = LocalNorthboundProvider(config)
        self.verification_provider = LocalVerificationImportProvider(config)
        self.strategy_engine = PrimaryStrategyEngine(config.strategy)
        self.gate_verifier = SecondaryGateVerifier(config.strategy)
        self.announcement_hard_gate = AnnouncementHardGate()
        self.broker = MockBrokerAdapter()
        self.last_announcement_gate_summary: dict[str, Any] = {}
        self.last_provider_health_summary: dict[str, Any] = {}

    def run(
        self,
        trade_date: str,
        verification_session_date: str | None = None,
        persist_outputs: bool = True,
    ) -> DailyRunResult:
        run_id = self._run_id(trade_date)
        metrics = RunMetrics()
        manifest = RunManifest(
            run_id=run_id,
            trade_date=trade_date,
            verification_session_date=verification_session_date,
            status=RunStatus.RUNNING,
            config_hash=self.config.config_hash,
            strategy_id=self.config.strategy.strategy_id,
        )
        audit_logger = AuditLogger(
            self.store,
            self.config.path(self.config.system.paths.logs_dir) / f"strategy_audit_{trade_date.replace('-', '')}.jsonl",
        )
        audit_logger.emit("pipeline_started", run_id=run_id, trade_date=trade_date)

        calendar_rows = self.calendar_provider.get_calendar(trade_date, verification_session_date or trade_date)
        universe_rows = self.universe_provider.get_universe(trade_date)
        symbols = [row["symbol"] for row in universe_rows]
        announcement_rows = self.announcement_provider.list_announcements(
            f"{trade_date}T00:00:00", f"{trade_date}T23:59:59"
        )
        announcement_gate = self.announcement_hard_gate.evaluate(
            announcement_rows,
            symbols=symbols,
            trade_date=trade_date,
        )
        self.last_announcement_gate_summary = {
            "block_all": announcement_gate.block_all,
            "block_all_reason_codes": list(announcement_gate.block_all_reason_codes),
            "blocked_symbol_reasons": dict(announcement_gate.blocked_symbol_reasons),
            "source_row_count": announcement_gate.source_row_count,
            "trusted_row_count": len(announcement_gate.trusted_rows),
        }
        trusted_announcement_rows = announcement_gate.trusted_rows
        report_periods = sorted({row["report_period"] for row in trusted_announcement_rows})
        financial_rows = self.financial_provider.get_financial_reports(symbols, report_periods)
        market_rows = self.market_provider.get_eod_bars(symbols, "1900-01-01", verification_session_date or trade_date)
        capital_rows = self.capital_provider.get_capital_flow(symbols, trade_date, trade_date)
        northbound_rows = self.northbound_provider.get_holdings(symbols, trade_date, trade_date)
        self.last_provider_health_summary = self.provider_health_summary()

        if persist_outputs:
            self._write_raw_snapshot(run_id, trade_date, "calendar", calendar_rows)
            self._write_raw_snapshot(run_id, trade_date, "universe", universe_rows)
            self._write_raw_snapshot(run_id, trade_date, "announcements", announcement_rows)
            self._write_raw_snapshot(run_id, trade_date, "fundamentals", financial_rows)
            self._write_raw_snapshot(run_id, trade_date, "market_bars", market_rows)
            self._write_raw_snapshot(run_id, trade_date, "capital_flow", capital_rows)
            self._write_raw_snapshot(run_id, trade_date, "northbound", northbound_rows)

        universe = normalize_security_master(universe_rows)
        announcements = normalize_announcements(trusted_announcement_rows)
        fundamentals = normalize_fundamentals(financial_rows)
        market = normalize_market(market_rows)
        capital = normalize_capital(capital_rows)
        capital_map = merge_capital_and_northbound(capital, northbound_rows, trade_date)
        technical_map = build_technical_snapshots(market, trade_date, self.config.strategy)
        fundamentals_map = {
            item.symbol: item
            for item in fundamentals
            if item.as_of_date <= trade_date
        }

        if persist_outputs:
            self._write_normalized_snapshot(trade_date, "universe", universe)
            self._write_normalized_snapshot(trade_date, "announcements", announcements)
            self._write_normalized_snapshot(trade_date, "fundamentals", fundamentals)
            self._write_normalized_snapshot(trade_date, "market", market)
            self._write_normalized_snapshot(trade_date, "capital", list(capital_map.values()))
            self._write_features_snapshot(trade_date, "technical", list(technical_map.values()))

        manifest.stages.append(
            self._stage_dict(
                "announcement_hard_gate",
                "blocked" if announcement_gate.block_all or announcement_gate.blocked_symbol_reasons else "completed",
                {
                    "source_rows": announcement_gate.source_row_count,
                    "trusted_rows": len(trusted_announcement_rows),
                    "blocked_symbols": len(announcement_gate.blocked_symbol_reasons),
                    "block_all": announcement_gate.block_all,
                    "block_all_reason_codes": announcement_gate.block_all_reason_codes,
                },
            )
        )
        audit_logger.emit(
            "announcement_hard_gate_completed",
            run_id=run_id,
            source_rows=announcement_gate.source_row_count,
            trusted_rows=len(trusted_announcement_rows),
            blocked_symbols=len(announcement_gate.blocked_symbol_reasons),
            block_all=announcement_gate.block_all,
            block_all_reason_codes=announcement_gate.block_all_reason_codes,
        )

        primary = self.strategy_engine.run(run_id, trade_date, universe, fundamentals_map, capital_map, technical_map)
        provisional_candidates = primary.candidates
        decisions = primary.decisions
        gate_blocked_candidates: list[CandidateRecord] = []
        gate_passed_candidates: list[CandidateRecord] = []
        for candidate in provisional_candidates:
            reasons = announcement_gate.reasons_for_symbol(candidate.symbol)
            if not reasons:
                gate_passed_candidates.append(candidate)
                continue
            transition_candidate_state(candidate, CandidateState.MANUAL_REVIEW_REQUIRED)
            candidate.capital_status = GateStatus.MANUAL_REVIEW
            candidate.technical_status = GateStatus.MANUAL_REVIEW
            candidate.risk_flags = sorted(set(candidate.risk_flags + reasons))
            gate_blocked_candidates.append(candidate)
        metrics.inc("provisional_candidates", len(gate_passed_candidates))
        metrics.inc("primary_rejections", sum(1 for item in decisions if item.publish_result == "rejected"))
        metrics.inc("announcement_hard_blocked_candidates", len(gate_blocked_candidates))
        manifest.stages.append(self._stage_dict("primary_filter_and_rank", "completed", {"candidates": len(gate_passed_candidates)}))
        audit_logger.emit("primary_filter_completed", run_id=run_id, candidates=len(gate_passed_candidates))

        approved: list[CandidateRecord] = []
        pending: list[CandidateRecord] = list(gate_passed_candidates)
        manual_review: list[CandidateRecord] = list(gate_blocked_candidates)
        verification_payload: list[dict[str, Any]] = []
        rejected_gate_rows: list[dict[str, Any]] = [
            self._candidate_rejection_row(item, "announcement_hard_gate")
            for item in gate_blocked_candidates
        ]

        if verification_session_date and gate_passed_candidates:
            verification_rows = self.verification_provider.get_verification_records(trade_date, verification_session_date)
            if persist_outputs:
                self._write_raw_snapshot(run_id, trade_date, "verification_import", verification_rows)
            verification_records = normalize_verifications(verification_rows, run_id)
            gate_result = self.gate_verifier.run(gate_passed_candidates, verification_records)
            approved = gate_result.approved
            pending = gate_result.pending
            manual_review = gate_blocked_candidates + gate_result.manual_review
            verification_payload = [item.to_dict() for item in gate_result.verification_results]
            rejected_gate_rows = [self._candidate_rejection_row(item, "secondary_gate") for item in gate_result.rejected]
            rejected_gate_rows.extend(
                self._candidate_rejection_row(item, "announcement_hard_gate")
                for item in gate_blocked_candidates
            )
            metrics.inc("approved_candidates", len(approved))
            metrics.inc("pending_candidates", len(pending))
            metrics.inc("manual_review_candidates", len(manual_review))
            metrics.inc("rejected_candidates", len(gate_result.rejected))
            manifest.stages.append(
                self._stage_dict(
                    "next_day_secondary_verification",
                    "completed",
                    {
                        "approved": len(approved),
                        "pending": len(pending),
                        "manual_review": len(manual_review),
                        "rejected": len(gate_result.rejected),
                    },
                )
            )
            audit_logger.emit(
                "secondary_gate_completed",
                run_id=run_id,
                approved=len(approved),
                pending=len(pending),
                manual_review=len(manual_review),
            )
        else:
            metrics.inc("pending_candidates", len(pending))
            metrics.inc("manual_review_candidates", len(manual_review))
            manifest.stages.append(
                self._stage_dict(
                    "next_day_secondary_verification",
                    "blocked" if announcement_gate.block_all else "skipped",
                    {},
                )
            )
        self.last_provider_health_summary = self.provider_health_summary()

        order_intents = [intent.to_dict() for intent in build_order_intents(approved, self.config.execution)]
        broker_receipts = [self.broker.submit_order(self._dict_to_intent(intent)) for intent in order_intents]
        metrics.inc("paper_orders", len(order_intents))
        manifest.stages.append(self._stage_dict("paper_order_preview", "completed", {"orders": len(order_intents)}))

        alerts = build_alerts(metrics.as_dict(), self.config.system.alerts)
        manifest.counts = metrics.as_dict()
        manifest.alerts = alerts
        manifest.status = (
            RunStatus.BLOCKED
            if announcement_gate.block_all
            else RunStatus.DEGRADED if pending or manual_review else RunStatus.SUCCEEDED
        )
        audit_logger.emit("pipeline_completed", run_id=run_id, status=manifest.status.value)
        if persist_outputs:
            audit_logger.flush()

        result = DailyRunResult(
            manifest=manifest,
            provisional_candidates=gate_passed_candidates,
            approved_candidates=approved,
            pending_candidates=pending,
            manual_review_candidates=manual_review,
            order_intents=order_intents,
            broker_receipts=broker_receipts,
            decisions=decisions,
            rejected_decisions=self._decision_rows(decisions) + rejected_gate_rows,
            verification_results=verification_payload,
        )

        if persist_outputs:
            self._write_outputs(result)

        return result

    def provider_health_summary(self) -> dict[str, Any]:
        return {
            "calendar": self._provider_health(self.calendar_provider, "calendar"),
            "universe": self._provider_health(self.universe_provider, "universe"),
            "announcements": self._provider_health(self.announcement_provider, "announcements"),
            "fundamentals": self._provider_health(self.financial_provider, "fundamentals"),
            "market_bars": self._provider_health(self.market_provider, "market_bars"),
            "capital_flow": self._provider_health(self.capital_provider, "capital_flow"),
            "northbound": self._provider_health(self.northbound_provider, "northbound"),
            "verification_import": self._provider_health(self.verification_provider, "verification_import"),
        }

    def _run_id(self, trade_date: str) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"{trade_date.replace('-', '')}_{stamp}"

    def _write_raw_snapshot(self, run_id: str, trade_date: str, capability: str, rows: list[dict[str, Any]]) -> None:
        path = self.config.path(self.config.system.paths.raw_dir) / f"{capability}_{trade_date.replace('-', '')}_{run_id}.json"
        self.store.write_json(path, rows)

    def _write_normalized_snapshot(self, trade_date: str, name: str, rows: list[object]) -> None:
        path = self.config.path(self.config.system.paths.normalized_dir) / f"{name}_{trade_date.replace('-', '')}.json"
        self.store.write_json(path, rows)

    def _write_features_snapshot(self, trade_date: str, name: str, rows: list[object]) -> None:
        path = self.config.path(self.config.system.paths.features_dir) / f"{name}_{trade_date.replace('-', '')}.json"
        self.store.write_json(path, rows)

    def _write_outputs(self, result: DailyRunResult) -> None:
        date_slug = result.manifest.trade_date.replace("-", "")
        candidates_dir = self.config.path(self.config.system.paths.candidates_dir)
        dry_run_dir = self.config.path(self.config.system.paths.dry_run_dir)
        manifests_dir = self.config.path(self.config.system.paths.manifests_dir)

        self.store.write_json(
            candidates_dir / f"provisional_candidates_{date_slug}.json",
            [candidate.to_dict() for candidate in result.provisional_candidates],
        )
        self.store.write_markdown(
            candidates_dir / f"provisional_candidates_{date_slug}.md",
            self._render_candidate_markdown("Provisional Candidates", result.provisional_candidates),
        )
        self.store.write_json(
            candidates_dir / f"verified_candidates_{date_slug}.json",
            [candidate.to_dict() for candidate in result.approved_candidates],
        )
        self.store.write_markdown(
            candidates_dir / f"verified_candidates_{date_slug}.md",
            self._render_candidate_markdown("Verified Candidates", result.approved_candidates),
        )
        self.store.write_csv(
            candidates_dir / f"rejected_candidates_{date_slug}.csv",
            result.rejected_decisions,
        )
        self.store.write_json(dry_run_dir / f"paper_orders_{date_slug}.json", result.order_intents)
        self.store.write_json(manifests_dir / f"run_manifest_{date_slug}.json", result.manifest)
        config_snapshot_path = manifests_dir / f"config_snapshot_{date_slug}.yaml"
        config_snapshot_path.write_text(
            yaml.safe_dump(self.config.to_dict(), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

    def _render_candidate_markdown(self, title: str, candidates: list[CandidateRecord]) -> str:
        lines = [f"# {title}", "", "| Rank | Symbol | Total | State | Risks |", "|---|---|---:|---|---|"]
        for candidate in candidates:
            lines.append(
                f"| {candidate.rank or '-'} | {candidate.symbol} | {candidate.score_breakdown.get('total', 0):.2f} | {candidate.candidate_state.value} | {'; '.join(candidate.risk_flags) or '-'} |"
            )
        if len(lines) == 4:
            lines.append("| - | - | 0.00 | - | - |")
        return "\n".join(lines) + "\n"

    def _decision_rows(self, decisions: list[DecisionRecord]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for decision in decisions:
            if decision.publish_result != "rejected":
                continue
            rows.append(
                {
                    "symbol": decision.symbol,
                    "trade_date": decision.trade_date,
                    "stage": "primary_filter",
                    "reason_codes": "|".join(decision.reason_codes),
                }
            )
        return rows

    def _candidate_rejection_row(self, candidate: CandidateRecord, stage: str) -> dict[str, Any]:
        return {
            "symbol": candidate.symbol,
            "trade_date": candidate.trade_date,
            "stage": stage,
            "reason_codes": "|".join(sorted(set(candidate.risk_flags))),
        }

    def _stage_dict(self, name: str, status: str, details: dict[str, Any]) -> dict[str, Any]:
        stage = StageResult(name=name, status=status, details=details)
        return {
            "name": stage.name,
            "status": stage.status,
            "details": stage.details,
        }

    def _dict_to_intent(self, payload: dict[str, Any]) -> object:
        from auto_stock_pool.domain.models import PaperOrderIntent

        return PaperOrderIntent(**payload)

    def _provider_health(self, provider: object, capability: str) -> dict[str, Any]:
        if hasattr(provider, "health_snapshot"):
            return provider.health_snapshot()
        return {
            "capability": capability,
            "state": "healthy",
            "selected_source_type": "custom_provider",
            "selected_provider_name": type(provider).__name__,
            "fallback_used": False,
            "manual_review_required": False,
            "fail_closed": False,
            "reason_codes": [],
            "row_count": 0,
            "attempts": [],
        }
