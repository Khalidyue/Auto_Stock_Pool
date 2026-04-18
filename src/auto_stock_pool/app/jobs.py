from __future__ import annotations

import json
import hashlib
from pathlib import Path

from ..backtest.engine import ReplayBacktestEngine
from ..config.loader import load_app_config
from ..intraday.operator import (
    build_intraday_operator_bundle,
    build_operator_action,
    load_jsonl_rows,
    merge_manual_inputs,
    resolve_operator_paths,
)
from ..intraday.decision.render import (
    build_session_alerts_payload,
    build_session_recommendations_payload,
    build_suppressed_alerts_payload,
    render_decision_summary_markdown,
    render_session_alerts_markdown,
    render_session_recommendations_markdown,
    render_suppressed_alerts_markdown,
)
from ..intraday.replay.store import SessionReplayStore
from ..intraday.session.orchestrator import IntradaySessionOrchestrator
from ..orchestration.pipeline import DailyPipeline
from ..premarket.facade import DailyPremarketSeedProvider
from ..runtime.registry import RuntimeRegistry
from ..runtime.review import build_review_bundle, build_transition_payload
from ..runtime.reporting import (
    build_backtest_summary,
    build_daily_summary,
    build_intraday_replay_summary,
    build_intraday_summary,
    build_premarket_seed_summary,
)
from ..storage.factory import build_artifact_store


def run_daily_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = (
        f"run-daily:{profile}:{trade_date}:{verification_session_date or 'no_verification'}:{config.config_hash}"
    )
    ticket = registry.start_run(
        "run-daily",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    store.bind_context(
        job_name="run-daily",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    pipeline = DailyPipeline(config, store=store)
    try:
        result = pipeline.run(trade_date=trade_date, verification_session_date=verification_session_date)
        store.bind_run_id(result.manifest.run_id)
        provider_health = pipeline.provider_health_summary()
        review_bundle = build_review_bundle(
            result=result,
            pipeline=pipeline,
            base_command=(
                f"python run.py re-verify --base-dir {base_dir} --profile {profile} "
                f"--trade-date {trade_date} --verification-session-date {verification_session_date or ''}"
            ).strip(),
        )
        _write_provider_health_artifacts(config, store, trade_date, provider_health)
        review_artifacts = _write_review_artifacts(
            config,
            store,
            trade_date,
            verification_session_date,
            review_bundle,
        )
        result.manifest.stages.append(
            {
                "name": "provider_health_summary",
                "status": "completed",
                "details": provider_health,
            }
        )
        result.manifest.stages.append(
            {
                "name": "manual_review_outputs",
                "status": "completed",
                "details": review_artifacts,
            }
        )
        manifest_path = config.path(config.system.paths.manifests_dir) / f"run_manifest_{trade_date.replace('-', '')}.json"
        store.write_json(manifest_path, result.manifest)
        store.flush_catalog()
        summary = build_daily_summary(
            result=result,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
            provider_health=provider_health,
            review_summary=review_bundle.payload.get("summary", {}),
        )
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"run-daily_{trade_date}_{verification_session_date or 'no_verification'}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(
                f"run-daily_{trade_date}_{verification_session_date or 'no_verification'}",
                summary,
            )
        registry.complete_run(
            ticket,
            status=result.manifest.status.value,
            run_id=result.manifest.run_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return result
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def reverify_manual_review_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str,
):
    return run_daily_job(
        base_dir=base_dir,
        profile=profile,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )


def build_premarket_seed_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = f"build-premarket-seed:{profile}:{trade_date}:{verification_session_date or 'no_verification'}:{config.config_hash}"
    ticket = registry.start_run(
        "build-premarket-seed",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    store.bind_context(
        job_name="build-premarket-seed",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    seed_provider = DailyPremarketSeedProvider(config, store=store)
    try:
        seed_result = seed_provider.build(trade_date=trade_date, verification_session_date=verification_session_date)
        seed_path = _write_session_seed_artifacts(config, store, seed_result.session_seed)
        store.bind_run_id(seed_result.session_seed.run_id)
        store.flush_catalog()
        summary = build_premarket_seed_summary(
            seed_result=seed_result,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
        )
        summary["seed_artifacts"] = seed_path
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"build-premarket-seed_{trade_date}_{verification_session_date or 'no_verification'}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(
                f"build-premarket-seed_{trade_date}_{verification_session_date or 'no_verification'}",
                summary,
            )
        registry.complete_run(
            ticket,
            status=seed_result.daily_result.manifest.status.value,
            run_id=seed_result.session_seed.run_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return seed_result
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def run_intraday_session_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
    event_path: str | None = None,
    event_source: str | None = None,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = (
        f"run-intraday-session:{profile}:{trade_date}:{verification_session_date or 'no_verification'}:"
        f"{event_source or 'profile'}:{_event_path_key(event_path)}:{config.config_hash}"
    )
    ticket = registry.start_run(
        "run-intraday-session",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_path=event_path,
        event_source=event_source,
    )
    store.bind_context(
        job_name="run-intraday-session",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_path=event_path,
        event_source=event_source,
    )
    try:
        seed_provider = DailyPremarketSeedProvider(config, store=store)
        seed_result = seed_provider.build(trade_date=trade_date, verification_session_date=verification_session_date)
        seed_artifacts = _write_session_seed_artifacts(config, store, seed_result.session_seed)
        operator_paths = resolve_operator_paths(config, trade_date)
        operator_actions = load_jsonl_rows(operator_paths["action_path"])
        session = IntradaySessionOrchestrator(config)
        result = session.run(
            session_seed=seed_result.session_seed,
            event_path=event_path,
            event_source=event_source,
            operator_actions=operator_actions,
        )
        store.bind_run_id(result.manifest.run_id)
        replay_store = SessionReplayStore(config, store)
        replay_artifacts = replay_store.persist(result)
        decision_artifacts = _write_intraday_decision_artifacts(config=config, store=store, result=result)
        provider_health_artifacts = _write_intraday_provider_health_artifacts(
            config,
            store,
            trade_date,
            result.provider_health,
        )
        intraday_review_artifacts = _write_intraday_review_artifacts(
            config=config,
            store=store,
            result=result,
            profile=profile,
            verification_session_date=verification_session_date,
            operator_paths=operator_paths,
            operator_actions=operator_actions,
            manual_input_summary=_intraday_manual_input_counts(operator_paths),
            baseline_result=None,
        )
        store.flush_catalog()
        summary = build_intraday_summary(
            result=result,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
            event_path=event_path,
        )
        summary["seed_artifacts"] = seed_artifacts
        summary["replay_artifacts"] = replay_artifacts
        summary["decision_artifacts"] = decision_artifacts
        summary["provider_health_artifacts"] = provider_health_artifacts
        summary["operator_review_artifacts"] = intraday_review_artifacts
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"run-intraday-session_{trade_date}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(f"run-intraday-session_{trade_date}", summary)
        registry.complete_run(
            ticket,
            status=result.manifest.status.value,
            run_id=result.manifest.run_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return result
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def replay_session_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
    event_path: str | None = None,
    event_source: str | None = None,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = (
        f"replay-session:{profile}:{trade_date}:{verification_session_date or 'no_verification'}:"
        f"{event_source or 'replay'}:{_event_path_key(event_path)}:{config.config_hash}"
    )
    ticket = registry.start_run(
        "replay-session",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_path=event_path,
        event_source=event_source,
    )
    store.bind_context(
        job_name="replay-session",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_path=event_path,
        event_source=event_source,
    )
    try:
        seed_provider = DailyPremarketSeedProvider(config, store=store)
        seed_result = seed_provider.build(trade_date=trade_date, verification_session_date=verification_session_date)
        replay_store = SessionReplayStore(config, store)
        resolved_event_path = event_path
        canonical_event_path = config.path(config.system.paths.replay_dir) / "intraday" / f"canonical_intraday_events_{trade_date.replace('-', '')}.jsonl"
        if resolved_event_path is None and canonical_event_path.exists():
            resolved_event_path = str(canonical_event_path)
        operator_paths = resolve_operator_paths(config, trade_date)
        operator_actions = load_jsonl_rows(operator_paths["action_path"])
        session = IntradaySessionOrchestrator(config)
        result = session.run(
            session_seed=seed_result.session_seed,
            event_path=resolved_event_path,
            event_source=event_source or "replay",
            operator_actions=operator_actions,
        )
        store.bind_run_id(result.manifest.run_id)
        replay_artifacts = replay_store.persist(result)
        decision_artifacts = _write_intraday_decision_artifacts(config=config, store=store, result=result)
        provider_health_artifacts = _write_intraday_provider_health_artifacts(
            config,
            store,
            trade_date,
            result.provider_health,
        )
        intraday_review_artifacts = _write_intraday_review_artifacts(
            config=config,
            store=store,
            result=result,
            profile=profile,
            verification_session_date=verification_session_date,
            operator_paths=operator_paths,
            operator_actions=operator_actions,
            manual_input_summary=_intraday_manual_input_counts(operator_paths),
            baseline_result=None,
        )
        store.flush_catalog()
        summary = build_intraday_replay_summary(
            result=result,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
        )
        summary["replay_artifacts"] = replay_artifacts
        summary["decision_artifacts"] = decision_artifacts
        summary["provider_health_artifacts"] = provider_health_artifacts
        summary["operator_review_artifacts"] = intraday_review_artifacts
        summary["event_path"] = resolved_event_path
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"replay-session_{trade_date}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(f"replay-session_{trade_date}", summary)
        registry.complete_run(
            ticket,
            status=result.manifest.status.value,
            run_id=result.manifest.run_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return result
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def re_evaluate_intraday_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None = None,
    event_path: str | None = None,
    action_path: str | None = None,
    manual_event_path: str | None = None,
    manual_override_path: str | None = None,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = (
        f"re-evaluate-intraday:{profile}:{trade_date}:{verification_session_date or 'no_verification'}:"
        f"{_event_path_key(event_path)}:{_event_path_key(action_path)}:{_event_path_key(manual_event_path)}:"
        f"{_event_path_key(manual_override_path)}:{config.config_hash}"
    )
    ticket = registry.start_run(
        "re-evaluate-intraday",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_path=event_path,
        action_path=action_path,
        manual_event_path=manual_event_path,
        manual_override_path=manual_override_path,
    )
    store.bind_context(
        job_name="re-evaluate-intraday",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_path=event_path,
        action_path=action_path,
        manual_event_path=manual_event_path,
        manual_override_path=manual_override_path,
    )
    try:
        seed_provider = DailyPremarketSeedProvider(config, store=store)
        seed_result = seed_provider.build(trade_date=trade_date, verification_session_date=verification_session_date)
        seed_artifacts = _write_session_seed_artifacts(config, store, seed_result.session_seed)
        operator_paths = resolve_operator_paths(
            config,
            trade_date,
            action_path=action_path,
            manual_event_path=manual_event_path,
            manual_override_path=manual_override_path,
        )
        resolved_event_path = _resolve_intraday_base_event_path(config, trade_date, event_path)
        baseline_result = _run_intraday_replay_once(
            config=config,
            session_seed=seed_result.session_seed,
            event_path=resolved_event_path,
            operator_actions=load_jsonl_rows(operator_paths["action_path"]),
        )
        base_rows = load_jsonl_rows(Path(resolved_event_path))
        manual_rows = load_jsonl_rows(operator_paths["manual_event_path"])
        override_rows = load_jsonl_rows(operator_paths["manual_override_path"])
        merged_rows, manual_input_summary = merge_manual_inputs(
            base_rows=base_rows,
            manual_event_rows=manual_rows,
            manual_override_rows=override_rows,
        )
        manual_replay_input_path = operator_paths["artifact_dir"] / f"manual_replay_input_{trade_date.replace('-', '')}.jsonl"
        store.write_jsonl(manual_replay_input_path, merged_rows)
        manual_input_summary["manual_replay_input_path"] = str(manual_replay_input_path.resolve()).replace("\\", "/")
        re_evaluated_result = _run_intraday_replay_once(
            config=config,
            session_seed=seed_result.session_seed,
            event_path=str(manual_replay_input_path),
            operator_actions=load_jsonl_rows(operator_paths["action_path"]),
        )
        store.bind_run_id(re_evaluated_result.manifest.run_id)
        variant_replay_artifacts = _write_intraday_variant_replay_artifacts(
            config=config,
            store=store,
            trade_date=trade_date,
            result=re_evaluated_result,
            variant_label="manual_re_evaluated",
        )
        decision_artifacts = _write_intraday_decision_artifacts(config=config, store=store, result=re_evaluated_result)
        provider_health_artifacts = _write_intraday_provider_health_artifacts(
            config,
            store,
            trade_date,
            re_evaluated_result.provider_health,
        )
        review_artifacts = _write_intraday_review_artifacts(
            config=config,
            store=store,
            result=re_evaluated_result,
            profile=profile,
            verification_session_date=verification_session_date,
            operator_paths=operator_paths,
            operator_actions=load_jsonl_rows(operator_paths["action_path"]),
            manual_input_summary=manual_input_summary,
            baseline_result=baseline_result,
        )
        store.flush_catalog()
        summary = build_intraday_replay_summary(
            result=re_evaluated_result,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
        )
        summary["seed_artifacts"] = seed_artifacts
        summary["event_path"] = resolved_event_path
        summary["manual_replay_input_path"] = str(manual_replay_input_path.resolve()).replace("\\", "/")
        summary["provider_health_artifacts"] = provider_health_artifacts
        summary["decision_artifacts"] = decision_artifacts
        summary["operator_review_artifacts"] = review_artifacts
        summary["re_evaluated_replay_artifacts"] = variant_replay_artifacts
        summary["manual_input_summary"] = manual_input_summary
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"re-evaluate-intraday_{trade_date}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(f"re-evaluate-intraday_{trade_date}", summary)
        registry.complete_run(
            ticket,
            status=re_evaluated_result.manifest.status.value,
            run_id=re_evaluated_result.manifest.run_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return re_evaluated_result
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def record_intraday_action_job(
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None,
    operator_id: str,
    action_type: str,
    symbol: str,
    event_time: str,
    alert_tier: str,
    reason_codes: list[str],
    source_refs: list[str],
    note: str = "",
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = (
        f"record-intraday-action:{profile}:{trade_date}:{symbol}:{event_time}:{alert_tier}:{action_type}:{config.config_hash}"
    )
    ticket = registry.start_run(
        "record-intraday-action",
        logical_run_key,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        operator_id=operator_id,
        action_type=action_type,
        symbol=symbol,
        event_time=event_time,
        alert_tier=alert_tier,
    )
    store.bind_context(
        job_name="record-intraday-action",
        logical_run_key=logical_run_key,
        ticket_id=ticket.ticket_id,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        operator_id=operator_id,
        action_type=action_type,
        symbol=symbol,
        event_time=event_time,
        alert_tier=alert_tier,
    )
    try:
        operator_paths = resolve_operator_paths(config, trade_date)
        existing_actions = load_jsonl_rows(operator_paths["action_path"])
        action = build_operator_action(
            trade_date=trade_date,
            operator_id=operator_id,
            action_type=action_type,
            symbol=symbol,
            event_time=event_time,
            alert_tier=alert_tier,
            reason_codes=reason_codes,
            source_refs=source_refs,
            note=note,
        )
        existing_actions.append(action)
        store.write_jsonl(operator_paths["action_path"], existing_actions)
        store.write_json(
            operator_paths["artifact_dir"] / f"operator_action_receipt_{trade_date.replace('-', '')}_{action['action_id']}.json",
            action,
        )
        store.flush_catalog()
        summary = {
            "job_name": "record-intraday-action",
            "trade_date": trade_date,
            "profile_name": profile,
            "run_id": action["action_id"],
            "action": action,
            "action_log_path": str(operator_paths["action_path"].resolve()).replace("\\", "/"),
            "artifacts": store.artifact_records(),
        }
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"record-intraday-action_{trade_date}_{action['action_id']}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(f"record-intraday-action_{trade_date}_{action['action_id']}", summary)
        registry.complete_run(
            ticket,
            status="succeeded",
            run_id=action["action_id"],
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return action
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def run_backtest_job(
    base_dir: str | Path,
    profile: str,
    start_date: str,
    end_date: str,
):
    config = load_app_config(base_dir, profile)
    store = build_artifact_store(config)
    registry = RuntimeRegistry(config)
    logical_run_key = f"run-backtest:{profile}:{start_date}:{end_date}:{config.config_hash}"
    ticket = registry.start_run(
        "run-backtest",
        logical_run_key,
        start_date=start_date,
        end_date=end_date,
    )
    store.bind_context(
        job_name="run-backtest",
        logical_run_key=logical_run_key,
        run_id=ticket.ticket_id,
        ticket_id=ticket.ticket_id,
        start_date=start_date,
        end_date=end_date,
    )
    pipeline = DailyPipeline(config, store=store)
    try:
        calendar_rows = pipeline.calendar_provider.get_calendar(start_date, "9999-12-31")
        engine = ReplayBacktestEngine(pipeline, calendar_rows)
        report = engine.run(start_date=start_date, end_date=end_date)
        backtest_path = config.path(config.system.paths.backtests_dir) / (
            f"backtest_{start_date.replace('-', '')}_{end_date.replace('-', '')}.json"
        )
        pipeline.store.write_json(backtest_path, report)
        store.flush_catalog()
        summary = build_backtest_summary(
            report=report,
            profile_name=profile,
            config_hash=config.config_hash,
            artifacts=store.artifact_records(),
            start_date=start_date,
            end_date=end_date,
            run_id=ticket.ticket_id,
        )
        if config.runtime.observability.emit_result_summary:
            summary_path = registry.write_summary(
                f"run-backtest_{start_date}_{end_date}",
                summary,
            )
            summary["summary_path"] = str(summary_path.resolve()).replace("\\", "/")
            registry.write_summary(
                f"run-backtest_{start_date}_{end_date}",
                summary,
            )
        registry.complete_run(
            ticket,
            status="succeeded",
            run_id=ticket.ticket_id,
            summary=summary,
            artifacts=store.artifact_records(),
        )
        return report
    except Exception as exc:
        store.flush_catalog()
        registry.fail_run(ticket, exc, store.artifact_records())
        raise


def _write_provider_health_artifacts(config: object, store: object, trade_date: str, provider_health: dict) -> None:
    date_slug = trade_date.replace("-", "")
    manifests_dir = config.path(config.system.paths.manifests_dir)
    logs_dir = config.path(config.system.paths.logs_dir)
    store.write_json(manifests_dir / f"provider_health_{date_slug}.json", provider_health)
    store.write_jsonl(
        logs_dir / f"provider_health_{date_slug}.jsonl",
        [
            {
                "capability": capability,
                **payload,
            }
            for capability, payload in provider_health.items()
        ],
    )


def _write_intraday_provider_health_artifacts(config: object, store: object, trade_date: str, provider_health: dict) -> dict[str, str]:
    date_slug = trade_date.replace("-", "")
    manifests_dir = config.path(config.system.paths.manifests_dir)
    logs_dir = config.path(config.system.paths.logs_dir)
    json_path = manifests_dir / f"intraday_provider_health_{date_slug}.json"
    jsonl_path = logs_dir / f"intraday_provider_health_{date_slug}.jsonl"
    store.write_json(json_path, provider_health)
    store.write_jsonl(
        jsonl_path,
        [
            {
                "capability": capability,
                **payload,
            }
            for capability, payload in provider_health.items()
        ],
    )
    return {
        "json": str(json_path.resolve()).replace("\\", "/"),
        "jsonl": str(jsonl_path.resolve()).replace("\\", "/"),
    }


def _write_intraday_review_artifacts(
    *,
    config: object,
    store: object,
    result: object,
    profile: str,
    verification_session_date: str | None,
    operator_paths: dict[str, Path],
    operator_actions: list[dict[str, object]],
    manual_input_summary: dict[str, object],
    baseline_result: object | None,
) -> dict[str, str]:
    trade_date = result.manifest.trade_date
    date_slug = trade_date.replace("-", "")
    re_evaluate_command, record_action_command = _intraday_operator_commands(
        base_dir=config.base_dir,
        profile=profile,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
    )
    bundle = build_intraday_operator_bundle(
        result=result,
        profile_name=profile,
        operator_paths=operator_paths,
        re_evaluate_command=re_evaluate_command,
        record_action_command=record_action_command,
        operator_actions=operator_actions,
        manual_input_summary=manual_input_summary,
        baseline_result=baseline_result,
    )
    artifact_dir = operator_paths["artifact_dir"]
    queue_json = artifact_dir / f"operator_queue_{date_slug}.json"
    queue_md = artifact_dir / f"operator_queue_{date_slug}.md"
    alert_json = artifact_dir / f"alert_status_{date_slug}.json"
    alert_md = artifact_dir / f"alert_status_{date_slug}.md"
    manual_json = artifact_dir / f"manual_input_summary_{date_slug}.json"
    manual_md = artifact_dir / f"manual_input_summary_{date_slug}.md"
    diff_json = artifact_dir / f"manual_replay_diff_{date_slug}.json"
    diff_md = artifact_dir / f"manual_replay_diff_{date_slug}.md"
    store.write_json(queue_json, bundle.queue_payload)
    store.write_markdown(queue_md, bundle.queue_markdown)
    store.write_json(alert_json, bundle.alert_payload)
    store.write_markdown(alert_md, bundle.alert_markdown)
    store.write_json(manual_json, bundle.manual_input_payload)
    store.write_markdown(manual_md, bundle.manual_input_markdown)
    store.write_json(diff_json, bundle.diff_payload)
    store.write_markdown(diff_md, bundle.diff_markdown)
    return {
        "queue_json": str(queue_json.resolve()).replace("\\", "/"),
        "queue_markdown": str(queue_md.resolve()).replace("\\", "/"),
        "alert_json": str(alert_json.resolve()).replace("\\", "/"),
        "alert_markdown": str(alert_md.resolve()).replace("\\", "/"),
        "manual_input_json": str(manual_json.resolve()).replace("\\", "/"),
        "manual_input_markdown": str(manual_md.resolve()).replace("\\", "/"),
        "diff_json": str(diff_json.resolve()).replace("\\", "/"),
        "diff_markdown": str(diff_md.resolve()).replace("\\", "/"),
    }


def _write_intraday_decision_artifacts(
    *,
    config: object,
    store: object,
    result: object,
) -> dict[str, str]:
    trade_date = result.manifest.trade_date
    date_slug = trade_date.replace("-", "")
    reviews_dir = config.path(config.intraday.operator.operator_artifact_dir)
    alerts_json = reviews_dir / f"session_alerts_{date_slug}.json"
    alerts_md = reviews_dir / f"session_alerts_{date_slug}.md"
    recommendations_json = reviews_dir / f"session_recommendations_{date_slug}.json"
    recommendations_md = reviews_dir / f"session_recommendations_{date_slug}.md"
    suppressed_json = reviews_dir / f"suppressed_alerts_{date_slug}.json"
    suppressed_md = reviews_dir / f"suppressed_alerts_{date_slug}.md"
    summary_json = reviews_dir / f"decision_summary_{date_slug}.json"
    summary_md = reviews_dir / f"decision_summary_{date_slug}.md"

    alerts_payload = build_session_alerts_payload(result=result)
    recommendations_payload = build_session_recommendations_payload(result=result)
    suppressed_payload = build_suppressed_alerts_payload(result=result)
    decision_summary_payload = {
        "trade_date": trade_date,
        "run_id": result.manifest.run_id,
        **dict(result.decision_summary),
    }

    store.write_json(alerts_json, alerts_payload)
    store.write_markdown(alerts_md, render_session_alerts_markdown(alerts_payload))
    store.write_json(recommendations_json, recommendations_payload)
    store.write_markdown(recommendations_md, render_session_recommendations_markdown(recommendations_payload))
    store.write_json(suppressed_json, suppressed_payload)
    store.write_markdown(suppressed_md, render_suppressed_alerts_markdown(suppressed_payload))
    store.write_json(summary_json, decision_summary_payload)
    store.write_markdown(summary_md, render_decision_summary_markdown(decision_summary_payload))
    return {
        "session_alerts_json": str(alerts_json.resolve()).replace("\\", "/"),
        "session_alerts_markdown": str(alerts_md.resolve()).replace("\\", "/"),
        "session_recommendations_json": str(recommendations_json.resolve()).replace("\\", "/"),
        "session_recommendations_markdown": str(recommendations_md.resolve()).replace("\\", "/"),
        "suppressed_alerts_json": str(suppressed_json.resolve()).replace("\\", "/"),
        "suppressed_alerts_markdown": str(suppressed_md.resolve()).replace("\\", "/"),
        "decision_summary_json": str(summary_json.resolve()).replace("\\", "/"),
        "decision_summary_markdown": str(summary_md.resolve()).replace("\\", "/"),
    }


def _write_intraday_variant_replay_artifacts(
    *,
    config: object,
    store: object,
    trade_date: str,
    result: object,
    variant_label: str,
) -> dict[str, str]:
    date_slug = trade_date.replace("-", "")
    replay_dir = config.path(config.system.paths.replay_dir) / "intraday"
    manifests_dir = config.path(config.system.paths.manifests_dir)
    canonical_events_path = replay_dir / f"{variant_label}_events_{date_slug}.jsonl"
    event_audit_path = replay_dir / f"{variant_label}_event_audit_{date_slug}.json"
    frames_path = replay_dir / f"{variant_label}_frames_{date_slug}.jsonl"
    alerts_path = replay_dir / f"{variant_label}_alerts_{date_slug}.json"
    suppressed_alerts_path = replay_dir / f"{variant_label}_suppressed_alerts_{date_slug}.json"
    advice_path = replay_dir / f"{variant_label}_recommendations_{date_slug}.json"
    attribution_path = replay_dir / f"{variant_label}_attribution_{date_slug}.json"
    decision_summary_path = replay_dir / f"{variant_label}_decision_summary_{date_slug}.json"
    manifest_path = manifests_dir / f"{variant_label}_manifest_{date_slug}.json"
    store.write_jsonl(canonical_events_path, [event.to_dict() for event in result.canonical_events])
    store.write_json(event_audit_path, list(result.event_audit_rows))
    store.write_jsonl(frames_path, [frame.to_dict() for frame in result.frames])
    store.write_json(alerts_path, [alert.to_dict() for alert in result.alerts])
    store.write_json(suppressed_alerts_path, [alert.to_dict() for alert in result.suppressed_alerts])
    store.write_json(advice_path, [item.to_dict() for item in result.recommendations])
    store.write_json(attribution_path, [item.to_dict() for item in result.attributions])
    store.write_json(decision_summary_path, dict(result.decision_summary))
    store.write_json(manifest_path, result.manifest)
    return {
        "canonical_events": str(canonical_events_path.resolve()).replace("\\", "/"),
        "event_audit": str(event_audit_path.resolve()).replace("\\", "/"),
        "frames": str(frames_path.resolve()).replace("\\", "/"),
        "alerts": str(alerts_path.resolve()).replace("\\", "/"),
        "suppressed_alerts": str(suppressed_alerts_path.resolve()).replace("\\", "/"),
        "recommendations": str(advice_path.resolve()).replace("\\", "/"),
        "attribution": str(attribution_path.resolve()).replace("\\", "/"),
        "decision_summary": str(decision_summary_path.resolve()).replace("\\", "/"),
        "manifest": str(manifest_path.resolve()).replace("\\", "/"),
    }


def _write_review_artifacts(
    config: object,
    store: object,
    trade_date: str,
    verification_session_date: str | None,
    review_bundle: object,
    ) -> dict[str, str]:
    date_slug = trade_date.replace("-", "")
    session_slug = (
        (verification_session_date or review_bundle.payload.get("verification_session_date") or "no_verification")
        .replace("-", "")
    )
    reviews_dir = config.path(config.system.paths.reviews_dir)
    json_path = reviews_dir / f"manual_review_queue_{date_slug}.json"
    md_path = reviews_dir / f"manual_review_queue_{date_slug}.md"
    csv_path = reviews_dir / f"manual_review_queue_{date_slug}.csv"
    transition_json_path = reviews_dir / f"manual_review_transition_{date_slug}_{session_slug}.json"
    transition_md_path = reviews_dir / f"manual_review_transition_{date_slug}_{session_slug}.md"
    previous_payload = {}
    if json_path.exists():
        previous_payload = json.loads(json_path.read_text(encoding="utf-8"))
    transition_payload = build_transition_payload(
        current_payload=review_bundle.payload,
        previous_payload=previous_payload,
    )
    transition_markdown = _render_transition_markdown(transition_payload)
    review_bundle.payload["summary"]["idempotent_replay"] = transition_payload["idempotent_replay"]
    review_bundle.payload["summary"]["transition_counts"] = transition_payload["counts"]
    store.write_json(json_path, review_bundle.payload)
    store.write_markdown(md_path, review_bundle.markdown)
    store.write_csv(csv_path, review_bundle.payload.get("items", []))
    store.write_json(transition_json_path, transition_payload)
    store.write_markdown(transition_md_path, transition_markdown)
    return {
        "json": str(json_path.resolve()).replace("\\", "/"),
        "markdown": str(md_path.resolve()).replace("\\", "/"),
        "csv": str(csv_path.resolve()).replace("\\", "/"),
        "transition_json": str(transition_json_path.resolve()).replace("\\", "/"),
        "transition_markdown": str(transition_md_path.resolve()).replace("\\", "/"),
    }


def _write_session_seed_artifacts(config: object, store: object, session_seed: object) -> dict[str, str]:
    date_slug = session_seed.trade_date.replace("-", "")
    candidates_dir = config.path(config.system.paths.candidates_dir)
    json_path = candidates_dir / f"session_seed_{date_slug}.json"
    md_path = candidates_dir / f"session_seed_{date_slug}.md"
    store.write_json(json_path, session_seed)
    store.write_markdown(md_path, _render_session_seed_markdown(session_seed))
    return {
        "json": str(json_path.resolve()).replace("\\", "/"),
        "markdown": str(md_path.resolve()).replace("\\", "/"),
    }


def _render_transition_markdown(payload: dict) -> str:
    counts = payload.get("counts", {})
    lines = [
        "# Manual Review Transition",
        "",
        f"- Trade Date: {payload.get('trade_date')}",
        f"- Verification Session Date: {payload.get('verification_session_date')}",
        f"- Current Run: {payload.get('current_run_id')}",
        f"- Previous Run: {payload.get('previous_run_id')}",
        f"- Idempotent Replay: {payload.get('idempotent_replay')}",
        f"- Current Queue Hash: `{payload.get('current_queue_hash', '')}`",
        "",
        "## Transition Counts",
        "",
        f"- resolved_approved: {counts.get('resolved_approved', 0)}",
        f"- resolved_rejected: {counts.get('resolved_rejected', 0)}",
        f"- still_pending: {counts.get('still_pending', 0)}",
        f"- newly_unresolved: {counts.get('newly_unresolved', 0)}",
        f"- other: {counts.get('other', 0)}",
        "",
        "| Symbol | From | To | Type |",
        "|---|---|---|---|",
    ]
    for row in payload.get("transitions", []):
        lines.append(
            f"| {row.get('symbol')} | {row.get('from_state')} | {row.get('to_state')} | {row.get('transition_type')} |"
        )
    if not payload.get("transitions"):
        lines.append("| - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def _render_session_seed_markdown(session_seed: object) -> str:
    lines = [
        "# Session Seed",
        "",
        f"- Trade Date: {session_seed.trade_date}",
        f"- Verification Session Date: {session_seed.verification_session_date}",
        f"- Seed Source: {session_seed.seed_source}",
        f"- Watchlist Size: {len(session_seed.records)}",
        "",
        "| Symbol | Tier | Candidate State | Static Score | Risks |",
        "|---|---|---|---:|---|",
    ]
    for record in session_seed.records:
        lines.append(
            f"| {record.symbol} | {record.seed_tier} | {record.candidate_state} | {record.static_score:.2f} | {'; '.join(record.risk_flags) or '-'} |"
        )
    if not session_seed.records:
        lines.append("| - | - | - | 0.00 | - |")
    lines.append("")
    return "\n".join(lines)


def _event_path_key(event_path: str | None) -> str:
    if not event_path:
        return "config_default"
    path = Path(event_path)
    digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:8]
    return f"{path.name}_{digest}"


def _intraday_manual_input_counts(operator_paths: dict[str, Path]) -> dict[str, int]:
    return {
        "manual_event_count": len(load_jsonl_rows(operator_paths["manual_event_path"])),
        "manual_override_count": len(load_jsonl_rows(operator_paths["manual_override_path"])),
        "applied_override_count": 0,
        "unresolved_override_count": 0,
    }


def _resolve_intraday_base_event_path(config: object, trade_date: str, event_path: str | None) -> str:
    if event_path:
        return str((Path(event_path) if Path(event_path).is_absolute() else config.base_dir / event_path).resolve())
    canonical_event_path = config.path(config.system.paths.replay_dir) / "intraday" / f"canonical_intraday_events_{trade_date.replace('-', '')}.jsonl"
    if canonical_event_path.exists():
        return str(canonical_event_path.resolve())
    default_event_path = config.base_dir / config.intraday.session.event_path_template.format(trade_date=trade_date.replace("-", ""))
    return str(default_event_path.resolve())


def _run_intraday_replay_once(
    *,
    config: object,
    session_seed: object,
    event_path: str,
    operator_actions: list[dict[str, object]] | None = None,
) -> object:
    session = IntradaySessionOrchestrator(config)
    return session.run(
        session_seed=session_seed,
        event_path=event_path,
        event_source="replay",
        operator_actions=operator_actions,
    )


def _intraday_operator_commands(
    *,
    base_dir: str | Path,
    profile: str,
    trade_date: str,
    verification_session_date: str | None,
) -> tuple[str, str]:
    verify_part = (
        f" --verification-session-date {verification_session_date}"
        if verification_session_date
        else ""
    )
    re_evaluate = (
        f"python run.py re-evaluate-intraday --base-dir {base_dir} --profile {profile} "
        f"--trade-date {trade_date}{verify_part}"
    ).strip()
    record_action = (
        f"python run.py record-intraday-action --base-dir {base_dir} --profile {profile} "
        f"--trade-date {trade_date}{verify_part} --operator-id <operator> --action-type acknowledge_alert "
        f"--symbol <symbol> --event-time <event_time> --alert-tier <tier> --reason-code <reason> --source-ref <ref>"
    ).strip()
    return re_evaluate, record_action
