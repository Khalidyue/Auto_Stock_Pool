from __future__ import annotations

import argparse
import atexit
from pathlib import Path

from .artifacts import ArtifactService
from .context import resolve_default_context
from .job_gateway import JobGateway
from .job_runner import JobRunner
from .monitor import MonitorManager


def create_app(
    *,
    base_dir: str | Path,
    profile: str = "dev",
    trade_date: str | None = None,
    verification_session_date: str | None = None,
    event_source: str | None = None,
):
    try:
        from flask import Flask
    except ImportError as exc:
        raise RuntimeError("Flask is required to run the dashboard. Install project dependencies first.") from exc

    base_path = Path(base_dir).resolve()
    default_context = resolve_default_context(
        base_dir=base_path,
        profile=profile,
        trade_date=trade_date,
        verification_session_date=verification_session_date,
        event_source=event_source,
    )
    app = Flask(__name__, template_folder="templates", static_folder="static")
    artifacts = ArtifactService(base_path)
    gateway = JobGateway(base_path)
    runner = JobRunner()
    monitor = MonitorManager(runner=runner, gateway=gateway)
    app.config["DASHBOARD_DEFAULT_CONTEXT"] = default_context
    app.extensions["dashboard_artifacts"] = artifacts
    app.extensions["dashboard_gateway"] = gateway
    app.extensions["dashboard_runner"] = runner
    app.extensions["dashboard_monitor"] = monitor

    from .routes import register_routes

    register_routes(app)
    atexit.register(runner.shutdown)
    atexit.register(monitor.shutdown)
    return app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Auto Stock Pool operator console")
    parser.add_argument("--base-dir", default=str(Path.cwd()))
    parser.add_argument("--profile", default="dev")
    parser.add_argument("--trade-date")
    parser.add_argument("--verification-session-date")
    parser.add_argument("--event-source", default="replay")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    app = create_app(
        base_dir=args.base_dir,
        profile=args.profile,
        trade_date=args.trade_date,
        verification_session_date=args.verification_session_date,
        event_source=args.event_source,
    )
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
