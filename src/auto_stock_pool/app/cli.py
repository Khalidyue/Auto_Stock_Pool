from __future__ import annotations

import argparse
import json
from pathlib import Path

from .jobs import (
    build_premarket_seed_job,
    record_intraday_action_job,
    re_evaluate_intraday_job,
    replay_session_job,
    reverify_manual_review_job,
    run_backtest_job,
    run_daily_job,
    run_intraday_session_job,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Auto Stock Pool CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    daily = subparsers.add_parser("run-daily", help="Run the daily selection pipeline.")
    daily.add_argument("--base-dir", default=str(Path.cwd()))
    daily.add_argument("--profile", default="dev")
    daily.add_argument("--trade-date", required=True)
    daily.add_argument("--verification-session-date")

    backtest = subparsers.add_parser("run-backtest", help="Run the replay / backtest pipeline.")
    backtest.add_argument("--base-dir", default=str(Path.cwd()))
    backtest.add_argument("--profile", default="dev")
    backtest.add_argument("--start-date", required=True)
    backtest.add_argument("--end-date", required=True)

    reverify = subparsers.add_parser("re-verify", help="Re-run verification after manual import or review.")
    reverify.add_argument("--base-dir", default=str(Path.cwd()))
    reverify.add_argument("--profile", default="dev")
    reverify.add_argument("--trade-date", required=True)
    reverify.add_argument("--verification-session-date", required=True)

    seed = subparsers.add_parser("build-premarket-seed", help="Build the intraday session seed from the premarket subsystem.")
    seed.add_argument("--base-dir", default=str(Path.cwd()))
    seed.add_argument("--profile", default="dev")
    seed.add_argument("--trade-date", required=True)
    seed.add_argument("--verification-session-date")

    intraday = subparsers.add_parser("run-intraday-session", help="Run the intraday event-driven session skeleton.")
    intraday.add_argument("--base-dir", default=str(Path.cwd()))
    intraday.add_argument("--profile", default="dev")
    intraday.add_argument("--trade-date", required=True)
    intraday.add_argument("--verification-session-date")
    intraday.add_argument("--event-path")
    intraday.add_argument("--event-source", choices=["profile", "replay", "real"], default="profile")

    replay = subparsers.add_parser("replay-session", help="Replay the intraday session using the same seed and event path.")
    replay.add_argument("--base-dir", default=str(Path.cwd()))
    replay.add_argument("--profile", default="dev")
    replay.add_argument("--trade-date", required=True)
    replay.add_argument("--verification-session-date")
    replay.add_argument("--event-path")
    replay.add_argument("--event-source", choices=["profile", "replay", "real"], default="replay")

    re_evaluate_intraday = subparsers.add_parser(
        "re-evaluate-intraday",
        help="Replay intraday decisions after manual event import, override, or operator action input.",
    )
    re_evaluate_intraday.add_argument("--base-dir", default=str(Path.cwd()))
    re_evaluate_intraday.add_argument("--profile", default="dev")
    re_evaluate_intraday.add_argument("--trade-date", required=True)
    re_evaluate_intraday.add_argument("--verification-session-date")
    re_evaluate_intraday.add_argument("--event-path")
    re_evaluate_intraday.add_argument("--action-path")
    re_evaluate_intraday.add_argument("--manual-event-path")
    re_evaluate_intraday.add_argument("--manual-override-path")

    action = subparsers.add_parser(
        "record-intraday-action",
        help="Append an audited operator action for an intraday alert lifecycle.",
    )
    action.add_argument("--base-dir", default=str(Path.cwd()))
    action.add_argument("--profile", default="dev")
    action.add_argument("--trade-date", required=True)
    action.add_argument("--verification-session-date")
    action.add_argument("--operator-id", required=True)
    action.add_argument(
        "--action-type",
        required=True,
        choices=["acknowledge_alert", "suppress_alert", "close_alert", "escalate_alert", "reopen_alert"],
    )
    action.add_argument("--symbol", required=True)
    action.add_argument("--event-time", required=True)
    action.add_argument("--alert-tier", required=True, choices=["watch", "trigger", "defense", "info"])
    action.add_argument("--reason-code", action="append", dest="reason_codes", required=True)
    action.add_argument("--source-ref", action="append", dest="source_refs", required=True)
    action.add_argument("--note", default="")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run-daily":
        result = run_daily_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
        )
        print(
            f"run_id={result.manifest.run_id} provisional={len(result.provisional_candidates)} "
            f"approved={len(result.approved_candidates)} pending={len(result.pending_candidates)}"
        )
        return 0
    if args.command == "run-backtest":
        report = run_backtest_job(
            base_dir=args.base_dir,
            profile=args.profile,
            start_date=args.start_date,
            end_date=args.end_date,
        )
        print(f"days={report.summary.get('days', 0)} approved={report.summary.get('approved_candidates', 0)}")
        return 0
    if args.command == "re-verify":
        result = reverify_manual_review_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
        )
        transition_path = (
            Path(args.base_dir)
            / "runtime"
            / "reviews"
            / f"manual_review_transition_{args.trade_date.replace('-', '')}_{args.verification_session_date.replace('-', '')}.json"
        )
        transition_counts = {}
        if transition_path.exists():
            payload = json.loads(transition_path.read_text(encoding="utf-8"))
            transition_counts = payload.get("counts", {})
        print(
            f"reverify_run_id={result.manifest.run_id} approved={len(result.approved_candidates)} "
            f"pending={len(result.pending_candidates)} manual_review={len(result.manual_review_candidates)} "
            f"resolved_approved={transition_counts.get('resolved_approved', 0)} "
            f"still_pending={transition_counts.get('still_pending', 0)}"
        )
        return 0
    if args.command == "build-premarket-seed":
        result = build_premarket_seed_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
        )
        print(
            f"seed_run_id={result.session_seed.run_id} "
            f"watchlist={len(result.session_seed.records)} "
            f"excluded={len(result.session_seed.excluded_symbols)}"
        )
        return 0
    if args.command == "run-intraday-session":
        result = run_intraday_session_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
            event_path=args.event_path,
            event_source=args.event_source,
        )
        print(
            f"intraday_run_id={result.manifest.run_id} "
            f"events={result.summary.get('events_processed', 0)} "
            f"alerts={len(result.alerts)} "
            f"fingerprint={result.summary.get('result_fingerprint', '')}"
        )
        return 0
    if args.command == "replay-session":
        result = replay_session_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
            event_path=args.event_path,
            event_source=args.event_source,
        )
        print(
            f"replay_run_id={result.manifest.run_id} "
            f"events={result.summary.get('events_processed', 0)} "
            f"alerts={len(result.alerts)} "
            f"fingerprint={result.summary.get('result_fingerprint', '')}"
        )
        return 0
    if args.command == "re-evaluate-intraday":
        result = re_evaluate_intraday_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
            event_path=args.event_path,
            action_path=args.action_path,
            manual_event_path=args.manual_event_path,
            manual_override_path=args.manual_override_path,
        )
        print(
            f"re_evaluate_run_id={result.manifest.run_id} "
            f"events={result.summary.get('events_processed', 0)} "
            f"alerts={len(result.alerts)} "
            f"fingerprint={result.summary.get('result_fingerprint', '')}"
        )
        return 0
    if args.command == "record-intraday-action":
        action = record_intraday_action_job(
            base_dir=args.base_dir,
            profile=args.profile,
            trade_date=args.trade_date,
            verification_session_date=args.verification_session_date,
            operator_id=args.operator_id,
            action_type=args.action_type,
            symbol=args.symbol,
            event_time=args.event_time,
            alert_tier=args.alert_tier,
            reason_codes=args.reason_codes,
            source_refs=args.source_refs,
            note=args.note,
        )
        print(
            f"action_id={action['action_id']} "
            f"action_type={action['action_type']} "
            f"symbol={action['symbol']} "
            f"event_time={action['event_time']}"
        )
        return 0
    parser.error("Unknown command")
    return 2
