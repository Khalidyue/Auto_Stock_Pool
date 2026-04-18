"""CLI entry point for the lightweight personal tool."""

from __future__ import annotations

import argparse
import json
import sys

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.exceptions import PracticalToolsError
from pratical_tools.intraday_service import IntradayService, resolve_trade_date
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.premarket_service import PremarketService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lightweight personal A-share helper")
    parser.add_argument("--base-dir", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)

    premarket = subparsers.add_parser("run-premarket", help="Run fixture or real premarket selection.")
    _add_common_mode_args(premarket)
    premarket.add_argument("--trade-date", required=True)
    premarket.add_argument("--group-by", default="industry", choices=["industry", "concept", "custom"])
    premarket.add_argument("--sector", action="append", dest="sectors")
    premarket.add_argument("--symbol-limit", type=int)

    intraday = subparsers.add_parser("run-intraday", help="Run a single intraday watchlist refresh.")
    _add_common_mode_args(intraday)
    intraday.add_argument("--trade-date")
    intraday.add_argument("--symbols")
    intraday.add_argument("--iteration", type=int)

    smoke_premarket = subparsers.add_parser("smoke-premarket", help="Run a real or fixture premarket smoke test.")
    _add_common_mode_args(smoke_premarket)
    smoke_premarket.add_argument("--trade-date", required=True)
    smoke_premarket.add_argument("--symbol-limit", type=int, default=20)

    smoke_intraday = subparsers.add_parser("smoke-intraday", help="Run a short intraday smoke test.")
    _add_common_mode_args(smoke_intraday)
    smoke_intraday.add_argument("--trade-date")
    smoke_intraday.add_argument("--symbols", required=True)
    smoke_intraday.add_argument("--iterations", type=int, default=3)
    smoke_intraday.add_argument("--interval-seconds", type=int, default=60)

    smoke_hybrid = subparsers.add_parser("smoke-hybrid", help="Run premarket and intraday smoke tests together.")
    _add_common_mode_args(smoke_hybrid)
    smoke_hybrid.add_argument("--trade-date", required=True)
    smoke_hybrid.add_argument("--symbol-limit", type=int, default=10)
    smoke_hybrid.add_argument("--iterations", type=int, default=2)
    smoke_hybrid.add_argument("--interval-seconds", type=int, default=60)

    ui = subparsers.add_parser("ui", help="Start the PySide6 desktop app.")
    _add_common_mode_args(ui)
    ui.add_argument("--trade-date")

    return parser


def _add_common_mode_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data-mode",
        default=DataMode.FIXTURE.value,
        choices=[item.value for item in DataMode],
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = load_app_config(args.base_dir)
        data_mode = DataMode(args.data_mode)
        gateway = MarketDataGateway(config, data_mode)

        if args.command == "run-premarket":
            service = PremarketService(config, data_mode, gateway=gateway)
            result = service.run(
                args.trade_date,
                group_by=args.group_by,
                sector_names=args.sectors,
                symbol_limit=args.symbol_limit,
            )
            print(json.dumps(_premarket_summary(result), ensure_ascii=False, indent=2))
            return 0

        if args.command == "run-intraday":
            service = IntradayService(config, data_mode, gateway=gateway)
            result = service.monitor_once(
                symbols=_resolve_symbols(config, args.symbols),
                trade_date=resolve_trade_date(args.trade_date),
                iteration=args.iteration,
            )
            print(json.dumps(_intraday_summary(result), ensure_ascii=False, indent=2))
            return 0

        if args.command == "smoke-premarket":
            service = PremarketService(config, data_mode, gateway=gateway)
            result = service.run(
                args.trade_date,
                symbol_limit=args.symbol_limit,
                artifact_namespace="smoke/premarket",
            )
            print(json.dumps(_premarket_summary(result), ensure_ascii=False, indent=2))
            return 0

        if args.command == "smoke-intraday":
            service = IntradayService(config, data_mode, gateway=gateway)
            result = service.run_smoke(
                symbols=_resolve_symbols(config, args.symbols),
                trade_date=resolve_trade_date(args.trade_date),
                iterations=args.iterations,
                interval_seconds=args.interval_seconds,
                artifact_namespace="smoke/intraday",
            )
            print(json.dumps(_intraday_summary(result), ensure_ascii=False, indent=2))
            return 0

        if args.command == "smoke-hybrid":
            premarket_service = PremarketService(config, data_mode, gateway=gateway)
            premarket_result = premarket_service.run(
                args.trade_date,
                symbol_limit=args.symbol_limit,
                artifact_namespace="smoke/premarket",
            )
            watchlist_symbols = [candidate.symbol for candidate in premarket_result.candidates[: min(5, len(premarket_result.candidates))]]
            if not watchlist_symbols:
                raise PracticalToolsError("Hybrid smoke produced no premarket candidates to monitor.")
            intraday_service = IntradayService(config, data_mode, gateway=gateway)
            intraday_result = intraday_service.run_smoke(
                symbols=watchlist_symbols,
                trade_date=args.trade_date,
                iterations=args.iterations,
                interval_seconds=args.interval_seconds,
                artifact_namespace="smoke/intraday",
            )
            print(
                json.dumps(
                    {
                        "premarket": _premarket_summary(premarket_result),
                        "intraday": _intraday_summary(intraday_result),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        if args.command == "ui":
            from pratical_tools.ui.app import run_ui

            return run_ui(
                base_dir=args.base_dir,
                data_mode=data_mode,
                trade_date=resolve_trade_date(args.trade_date),
            )
    except PracticalToolsError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    parser.error("Unknown command")
    return 2


def _resolve_symbols(config: object, raw_symbols: str | None) -> list[str]:
    if raw_symbols:
        return [item.strip() for item in raw_symbols.split(",") if item.strip()]
    return list(config.watchlists.get("default_watchlist", []))


def _premarket_summary(result: object) -> dict[str, object]:
    return {
        "trade_date": result.trade_date,
        "data_mode": result.data_mode,
        "candidate_count": len(result.candidates),
        "rejection_count": len(result.rejections),
        "top_symbols": [candidate.symbol for candidate in result.candidates[:5]],
        "artifacts": result.artifact_paths,
    }


def _intraday_summary(result: object) -> dict[str, object]:
    return {
        "trade_date": result.trade_date,
        "data_mode": result.data_mode,
        "snapshot_count": len(result.snapshots),
        "alert_count": len(result.alerts),
        "symbols": [snapshot.symbol for snapshot in result.snapshots],
        "artifacts": result.artifact_paths,
    }


if __name__ == "__main__":
    raise SystemExit(main())
