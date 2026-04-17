from __future__ import annotations

import argparse
from pathlib import Path

from auto_stock_pool.app.jobs import run_backtest_job, run_daily_job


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
    parser.error("Unknown command")
    return 2
