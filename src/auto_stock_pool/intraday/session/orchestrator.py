from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.domain.enums import RunStatus
from auto_stock_pool.intraday.decision.engine import DecisionOutputEngine
from auto_stock_pool.intraday.events.policy import IntradayEventPolicy
from auto_stock_pool.intraday.events.source_reader import IntradayEventSourceReader
from auto_stock_pool.intraday.market_state.store import InMemoryMarketStateStore
from auto_stock_pool.intraday.models import (
    AttributionRecord,
    IntradaySessionManifest,
    IntradaySessionResult,
    ReplayFrame,
    ScoreSnapshot,
    SessionSeed,
    SignalState,
)
from auto_stock_pool.intraday.scoring.engine import CompositeScoreEngine
from auto_stock_pool.intraday.state_machine.engine import SignalStateMachine


@dataclass(slots=True)
class IntradaySessionDependencies:
    source_reader: IntradayEventSourceReader
    event_policy: IntradayEventPolicy
    market_store: InMemoryMarketStateStore
    scoring_engine: CompositeScoreEngine
    state_machine: SignalStateMachine
    decision_engine: DecisionOutputEngine


class IntradaySessionOrchestrator:
    def __init__(self, config: AppConfig, dependencies: IntradaySessionDependencies | None = None) -> None:
        self.config = config
        self.dependencies = dependencies or IntradaySessionDependencies(
            source_reader=IntradayEventSourceReader(config),
            event_policy=IntradayEventPolicy(config),
            market_store=InMemoryMarketStateStore(config),
            scoring_engine=CompositeScoreEngine(config),
            state_machine=SignalStateMachine(config.intraday.state_machine),
            decision_engine=DecisionOutputEngine(config),
        )

    def run(
        self,
        *,
        session_seed: SessionSeed,
        event_path: str | None = None,
        event_source: str | None = None,
        operator_actions: list[dict[str, Any]] | None = None,
    ) -> IntradaySessionResult:
        run_id = self._run_id(session_seed.trade_date)
        manifest = IntradaySessionManifest(
            run_id=run_id,
            trade_date=session_seed.trade_date,
            seed_run_id=session_seed.run_id,
            status=RunStatus.RUNNING,
            config_hash=self.config.config_hash,
        )
        frames: list[ReplayFrame] = []
        alerts = []
        suppressed_alerts = []
        recommendations = []
        attributions = []
        current_states: dict[str, SignalState] = {symbol: SignalState.IDLE for symbol in session_seed.symbols}
        current_scores: dict[str, ScoreSnapshot] = {}
        seed_map = session_seed.record_by_symbol()
        self.dependencies.decision_engine.reset(operator_actions=operator_actions)
        source_result = self.dependencies.source_reader.read(
            trade_date=session_seed.trade_date,
            session_seed=session_seed,
            event_path=event_path,
            event_source=event_source,
        )
        events, event_audit_rows, event_policy_counts = self.dependencies.event_policy.apply(source_result.events)
        manifest.stages.append({"name": "session_seed_loaded", "status": "completed", "details": {"symbols": len(seed_map)}})
        manifest.stages.append(
            {
                "name": "intraday_events_loaded",
                "status": "completed" if source_result.events else "blocked",
                "details": {
                    "events": len(source_result.events),
                    "source_mode": source_result.source_mode,
                    "provider_health": source_result.provider_health_overview,
                },
            }
        )
        manifest.stages.append(
            {
                "name": "intraday_event_policy",
                "status": "completed" if events else "blocked",
                "details": dict(event_policy_counts),
            }
        )

        for event in events:
            seed_profile = seed_map.get(event.symbol)
            if seed_profile is None:
                continue
            previous_state = current_states.get(event.symbol, SignalState.IDLE)
            previous_score = current_scores.get(event.symbol)
            market_state = self.dependencies.market_store.apply(event)
            pre_score = self.dependencies.scoring_engine.update(
                seed_profile,
                market_state,
                previous_state,
                previous_snapshot=previous_score,
            )
            transition = self.dependencies.state_machine.on_event(
                previous_state=previous_state,
                market_state=market_state,
                seed_profile=seed_profile,
                score_snapshot=pre_score,
            )
            current_states[event.symbol] = transition.to_state
            score_snapshot = self.dependencies.scoring_engine.update(
                seed_profile,
                market_state,
                transition.to_state,
                previous_snapshot=previous_score,
            )
            current_scores[event.symbol] = score_snapshot
            provider_context = self._provider_context_for_symbol(
                symbol=event.symbol,
                provider_health=result_provider_health(source_result),
                provider_overview=source_result.provider_health_overview,
            )
            decision = self.dependencies.decision_engine.evaluate(
                trade_date=session_seed.trade_date,
                event=event,
                seed_profile=seed_profile,
                market_state=market_state,
                transition=transition,
                score_snapshot=score_snapshot,
                provider_context=provider_context,
                provider_overview=source_result.provider_health_overview,
            )
            alert = decision.alert_decision
            recommendation = decision.action_recommendation
            attribution = AttributionRecord(
                symbol=event.symbol,
                event_time=event.event_time,
                signal_state=transition.to_state,
                total_score=score_snapshot.total_score,
                alert_tier=alert.alert_tier.value,
                explanation=transition.explanation,
                reason_codes=sorted(set(score_snapshot.reason_codes + transition.reason_codes)),
                source_refs=list(event.source_refs),
            )
            frame = ReplayFrame(
                symbol=event.symbol,
                trade_date=session_seed.trade_date,
                event=event,
                market_state=market_state,
                transition=transition,
                score_snapshot=score_snapshot,
                alert_decision=alert,
                recommendation=recommendation,
                decision_trace=decision.decision_trace,
                attribution=attribution,
            )
            frames.append(frame)
            attributions.append(attribution)
            if alert.should_emit:
                alerts.append(alert)
            elif self.config.intraday.alerts.persist_suppressed_alerts:
                suppressed_alerts.append(alert)
            if recommendation is not None and recommendation.should_publish:
                recommendations.append(recommendation)

        manifest.stages.append(
            {
                "name": "intraday_signal_evaluation",
                "status": "completed" if frames else "blocked",
                "details": {
                    "frames": len(frames),
                    "alerts": len(alerts),
                    "suppressed_alerts": len(suppressed_alerts),
                    "recommendations": len(recommendations),
                },
            }
        )
        decision_summary = self._build_decision_summary(
            frames=frames,
            alerts=alerts,
            suppressed_alerts=suppressed_alerts,
            recommendations=recommendations,
        )
        manifest.counts = {
            "tracked_symbols": len(seed_map),
            "source_events": len(source_result.events),
            "events_processed": len(events),
            "frames": len(frames),
            "alerts": len(alerts),
            "suppressed_alerts": len(suppressed_alerts),
            "recommendations": len(recommendations),
            "triggered_symbols": sum(1 for state in current_states.values() if state == SignalState.TRIGGERED),
            "defense_symbols": sum(1 for state in current_states.values() if state == SignalState.DEFENSE),
            "source_issue_symbols": len(source_result.source_issue_symbols),
            "rejected_events": event_policy_counts.get("rejected_events", 0),
            "stale_events": event_policy_counts.get("stale_events", 0),
        }
        manifest.alerts = [alert.message for alert in alerts]
        if not events:
            manifest.status = RunStatus.BLOCKED
        elif source_result.provider_health_overview.get("overall_state") != "healthy" or event_policy_counts.get("rejected_events", 0):
            manifest.status = RunStatus.DEGRADED
        else:
            manifest.status = RunStatus.SUCCEEDED
        fingerprint = hashlib.sha256(
            json.dumps(
                [
                    {
                        "symbol": frame.symbol,
                        "event_time": frame.event.event_time,
                        "state": frame.transition.to_state.value,
                        "score": frame.score_snapshot.total_score,
                        "alert": frame.alert_decision.alert_type.value,
                        "emit": frame.alert_decision.should_emit,
                        "recommendation": (
                            frame.recommendation.recommendation_type.value
                            if frame.recommendation and frame.recommendation.should_publish
                            else ""
                        ),
                    }
                    for frame in frames
                ],
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:16]
        summary = {
            "trade_date": session_seed.trade_date,
            "watchlist_size": len(seed_map),
            "events_processed": len(events),
            "source_events": len(source_result.events),
            "alerts_emitted": len(alerts),
            "alerts_suppressed": len(suppressed_alerts),
            "recommendations_emitted": len(recommendations),
            "final_states": {symbol: state.value for symbol, state in current_states.items()},
            "provider_health_overview": source_result.provider_health_overview,
            "source_issue_symbols": list(source_result.source_issue_symbols),
            "boundary_rejection_counts": dict(event_policy_counts),
            "result_fingerprint": fingerprint,
        }
        return IntradaySessionResult(
            manifest=manifest,
            session_seed=session_seed,
            source_mode=source_result.source_mode,
            frames=frames,
            canonical_events=events,
            event_audit_rows=event_audit_rows + source_result.audit_rows,
            alerts=alerts,
            suppressed_alerts=suppressed_alerts,
            recommendations=recommendations,
            attributions=attributions,
            provider_health=source_result.provider_health,
            provider_health_overview=source_result.provider_health_overview,
            decision_summary=decision_summary,
            summary=summary,
        )

    def _run_id(self, trade_date: str) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"intraday_{trade_date.replace('-', '')}_{stamp}"

    def _provider_context_for_symbol(
        self,
        *,
        symbol: str,
        provider_health: dict[str, Any],
        provider_overview: dict[str, Any],
    ) -> dict[str, Any]:
        intraday_payload = provider_health.get("intraday_events", {}) if isinstance(provider_health, dict) else {}
        symbol_state = dict(intraday_payload.get("symbol_states", {}).get(symbol, {}))
        if symbol_state:
            symbol_state.setdefault("state", intraday_payload.get("state", "healthy"))
            symbol_state.setdefault("reason_codes", [])
            symbol_state["overall_state"] = provider_overview.get("overall_state", "healthy")
            return symbol_state
        return {
            "state": intraday_payload.get("state", "healthy"),
            "reason_codes": list(intraday_payload.get("reason_codes", [])),
            "overall_state": provider_overview.get("overall_state", "healthy"),
        }

    def _build_decision_summary(
        self,
        *,
        frames: list[ReplayFrame],
        alerts: list[object],
        suppressed_alerts: list[object],
        recommendations: list[object],
    ) -> dict[str, Any]:
        candidate_count = sum(
            1
            for frame in frames
            if frame.alert_decision.alert_type.value
        )
        cooldown_count = sum(
            1 for alert in suppressed_alerts
            if "ALERT_COOLDOWN_ACTIVE" in alert.reason_codes
        )
        dedupe_count = sum(
            1 for alert in suppressed_alerts
            if "ALERT_DEDUPE_SUPPRESSED" in alert.reason_codes
        )
        source_issue_count = sum(
            1 for alert in suppressed_alerts
            if "SOURCE_HEALTH_SUPPRESSED" in alert.reason_codes
        )
        operator_count = sum(
            1 for alert in suppressed_alerts
            if any(code.startswith("OPERATOR_ALERT_") for code in alert.reason_codes)
        )
        suppressed_count = len(suppressed_alerts)
        return {
            "candidate_alert_count_before_policy": candidate_count,
            "emitted_alert_count_after_policy": len(alerts),
            "suppressed_alert_count": suppressed_count,
            "cooldown_suppressed_count": cooldown_count,
            "dedupe_suppressed_count": dedupe_count,
            "source_issue_suppressed_count": source_issue_count,
            "operator_suppressed_count": operator_count,
            "recommendation_count": len(recommendations),
            "noise_reduction_ratio": round((suppressed_count / candidate_count), 4) if candidate_count else 0.0,
        }


def result_provider_health(source_result: object) -> dict[str, Any]:
    return dict(getattr(source_result, "provider_health", {}))
