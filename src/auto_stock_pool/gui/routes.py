from __future__ import annotations

import re
from typing import Any

from flask import current_app, jsonify, redirect, render_template, request, url_for

from .context import DashboardContext, derive_context_from_args


_SPLIT_LIST_RE = re.compile(r"[\n,;]+")
_JOB_NAMES = {
    "run-daily",
    "run-backtest",
    "re-verify",
    "build-premarket-seed",
    "run-intraday-session",
    "replay-session",
    "record-intraday-action",
    "re-evaluate-intraday",
}


def register_routes(app: Any) -> None:
    @app.get("/")
    def home() -> Any:
        context = _current_context(request.args.to_dict())
        return redirect(url_for("intraday_page", **context.as_dict()))

    @app.get("/premarket")
    def premarket_page() -> Any:
        context = _current_context(request.args.to_dict())
        payload = _artifacts().get_premarket_payload(context)
        return render_template(
            "premarket.html",
            shell=_shell(context, current_page="premarket"),
            payload=payload,
            runner=_runner().snapshot(),
            monitor=_monitor().status(),
            auto_refresh_api="",
            current_path=request.path,
        )

    @app.get("/intraday")
    def intraday_page() -> Any:
        context = _current_context(request.args.to_dict())
        payload = _artifacts().get_intraday_payload(context)
        return render_template(
            "intraday_overview.html",
            shell=_shell(context, current_page="intraday"),
            payload=payload,
            runner=_runner().snapshot(),
            monitor=_monitor().status(),
            auto_refresh_api=url_for("api_intraday"),
            current_path=request.path,
        )

    @app.get("/alerts")
    def alerts_page() -> Any:
        context = _current_context(request.args.to_dict())
        payload = _artifacts().get_alerts_payload(context)
        return render_template(
            "alerts.html",
            shell=_shell(context, current_page="alerts"),
            payload=payload,
            runner=_runner().snapshot(),
            monitor=_monitor().status(),
            auto_refresh_api=url_for("api_alerts"),
            current_path=request.path,
        )

    @app.get("/operator")
    def operator_page() -> Any:
        context = _current_context(request.args.to_dict())
        payload = _artifacts().get_operator_payload(context)
        return render_template(
            "operator.html",
            shell=_shell(context, current_page="operator"),
            payload=payload,
            runner=_runner().snapshot(),
            monitor=_monitor().status(),
            auto_refresh_api=url_for("api_operator"),
            current_path=request.path,
        )

    @app.get("/replay")
    def replay_page() -> Any:
        query = request.args.to_dict()
        context = _current_context(query)
        variant = _clean_text(query.get("variant")) or "baseline"
        payload = _artifacts().get_replay_payload(context, variant=variant)
        return render_template(
            "replay.html",
            shell=_shell(context, current_page="replay"),
            payload=payload,
            runner=_runner().snapshot(),
            monitor=_monitor().status(),
            auto_refresh_api="",
            current_path=request.path,
        )

    @app.get("/runs")
    def runs_page() -> Any:
        context = _current_context(request.args.to_dict())
        runner_snapshot = _runner().snapshot()
        monitor_status = _monitor().status()
        payload = _artifacts().get_runs_payload(context, runner_snapshot=runner_snapshot, monitor_status=monitor_status)
        return render_template(
            "runs.html",
            shell=_shell(context, current_page="runs"),
            payload=payload,
            runner=runner_snapshot,
            monitor=monitor_status,
            auto_refresh_api="",
            current_path=request.path,
        )

    @app.get("/api/context")
    def api_context() -> Any:
        context = _current_context(request.args.to_dict())
        return jsonify(
            {
                "context": context.as_dict(),
                "shell": _shell(context, current_page="api"),
                "runner": _runner().snapshot(),
                "monitor": _monitor().status(),
            }
        )

    @app.get("/api/premarket")
    def api_premarket() -> Any:
        context = _current_context(request.args.to_dict())
        return jsonify(_api_payload(context, _artifacts().get_premarket_payload(context)))

    @app.get("/api/intraday")
    def api_intraday() -> Any:
        context = _current_context(request.args.to_dict())
        return jsonify(_api_payload(context, _artifacts().get_intraday_payload(context)))

    @app.get("/api/alerts")
    def api_alerts() -> Any:
        context = _current_context(request.args.to_dict())
        return jsonify(_api_payload(context, _artifacts().get_alerts_payload(context)))

    @app.get("/api/operator")
    def api_operator() -> Any:
        context = _current_context(request.args.to_dict())
        return jsonify(_api_payload(context, _artifacts().get_operator_payload(context)))

    @app.get("/api/replay")
    def api_replay() -> Any:
        query = request.args.to_dict()
        context = _current_context(query)
        variant = _clean_text(query.get("variant")) or "baseline"
        return jsonify(_api_payload(context, _artifacts().get_replay_payload(context, variant=variant)))

    @app.get("/api/runs")
    def api_runs() -> Any:
        context = _current_context(request.args.to_dict())
        runner_snapshot = _runner().snapshot()
        monitor_status = _monitor().status()
        payload = _artifacts().get_runs_payload(context, runner_snapshot=runner_snapshot, monitor_status=monitor_status)
        return jsonify(_api_payload(context, payload))

    @app.get("/api/monitor/status")
    def api_monitor_status() -> Any:
        return jsonify(_monitor().status())

    @app.post("/api/jobs/<job_name>")
    def job_api(job_name: str) -> Any:
        if job_name not in _JOB_NAMES:
            return jsonify({"ok": False, "error": f"Unsupported job: {job_name}"}), 404
        body = _request_payload()
        scalar_body = _scalar_payload(body)
        context = _current_context(scalar_body)
        try:
            func, kwargs = _build_job_call(job_name=job_name, context=context, body=body)
        except (KeyError, ValueError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        result = _runner().submit(job_name=job_name, func=func, kwargs=kwargs, source="manual")
        return jsonify(
            {
                "ok": result.get("accepted", False),
                "request": {"job_name": job_name, "context": context.as_dict()},
                "result": result,
                "runner": _runner().snapshot(),
                "monitor": _monitor().status(),
            }
        )

    @app.post("/api/monitor/start")
    def monitor_start_api() -> Any:
        body = _request_payload()
        scalar_body = _scalar_payload(body)
        context = _current_context(scalar_body)
        event_source = _clean_text(scalar_body.get("monitor_event_source")) or _clean_text(scalar_body.get("event_source")) or "replay"
        event_path = _clean_text(scalar_body.get("event_path"))
        try:
            interval_seconds = int(_clean_text(scalar_body.get("interval_seconds")) or "60")
            status = _monitor().start(
                context=context,
                interval_seconds=interval_seconds,
                event_source=event_source,
                event_path=event_path,
            )
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify({"ok": True, "monitor": status, "runner": _runner().snapshot()})

    @app.post("/api/monitor/stop")
    def monitor_stop_api() -> Any:
        status = _monitor().stop()
        return jsonify({"ok": True, "monitor": status, "runner": _runner().snapshot()})


def _build_job_call(
    *,
    job_name: str,
    context: DashboardContext,
    body: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    gateway = _gateway()
    kwargs: dict[str, Any] = {
        "base_dir": str(context.base_dir),
        "profile": context.profile,
    }
    scalar_body = _scalar_payload(body)
    if job_name == "run-backtest":
        kwargs["start_date"] = _clean_text(scalar_body.get("start_date")) or context.trade_date
        kwargs["end_date"] = _clean_text(scalar_body.get("end_date")) or context.trade_date
        return gateway.resolve(job_name), kwargs

    kwargs["trade_date"] = _clean_text(scalar_body.get("trade_date")) or context.trade_date
    kwargs["verification_session_date"] = _clean_text(scalar_body.get("verification_session_date")) or context.verification_session_date

    if job_name in {"run-daily", "re-verify", "build-premarket-seed"}:
        if job_name == "re-verify" and not kwargs["verification_session_date"]:
            raise ValueError("verification_session_date is required for re-verify.")
        return gateway.resolve(job_name), kwargs

    if job_name in {"run-intraday-session", "replay-session"}:
        event_source = _clean_text(scalar_body.get("event_source")) or context.event_source or "profile"
        _validate_real_source(profile=context.profile, event_source=event_source)
        kwargs["event_source"] = event_source
        kwargs["event_path"] = _clean_text(scalar_body.get("event_path"))
        return gateway.resolve(job_name), kwargs

    if job_name == "record-intraday-action":
        kwargs.update(
            {
                "operator_id": _require_text(scalar_body.get("operator_id"), "operator_id"),
                "action_type": _require_text(scalar_body.get("action_type"), "action_type"),
                "symbol": _require_text(scalar_body.get("symbol"), "symbol"),
                "event_time": _require_text(scalar_body.get("event_time"), "event_time"),
                "alert_tier": _require_text(scalar_body.get("alert_tier"), "alert_tier"),
                "reason_codes": _require_list(body, "reason_codes", "reason_code", "reason_codes_text"),
                "source_refs": _require_list(body, "source_refs", "source_ref", "source_refs_text"),
                "note": _clean_text(scalar_body.get("note")) or "",
                "event_path": _clean_text(scalar_body.get("event_path")),
                "action_path": _clean_text(scalar_body.get("action_path")),
                "manual_event_path": _clean_text(scalar_body.get("manual_event_path")),
                "manual_override_path": _clean_text(scalar_body.get("manual_override_path")),
            }
        )
        follow_up = _clean_text(scalar_body.get("follow_up_action")) or "record-only"
        if follow_up == "record-and-re-evaluate":
            return gateway.record_and_re_evaluate, kwargs
        return gateway.resolve(job_name), kwargs

    if job_name == "re-evaluate-intraday":
        kwargs["event_path"] = _clean_text(scalar_body.get("event_path"))
        kwargs["action_path"] = _clean_text(scalar_body.get("action_path"))
        kwargs["manual_event_path"] = _clean_text(scalar_body.get("manual_event_path"))
        kwargs["manual_override_path"] = _clean_text(scalar_body.get("manual_override_path"))
        return gateway.resolve(job_name), kwargs

    raise KeyError(job_name)


def _api_payload(context: DashboardContext, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "context": context.as_dict(),
        **payload,
        "runner": _runner().snapshot(),
        "monitor": _monitor().status(),
    }


def _shell(context: DashboardContext, *, current_page: str) -> dict[str, Any]:
    return _artifacts().build_context_payload(context, current_page=current_page)


def _current_context(args: dict[str, Any]) -> DashboardContext:
    default_context = current_app.config["DASHBOARD_DEFAULT_CONTEXT"]
    return derive_context_from_args(default_context, _scalar_payload(args))


def _artifacts() -> Any:
    return current_app.extensions["dashboard_artifacts"]


def _gateway() -> Any:
    return current_app.extensions["dashboard_gateway"]


def _runner() -> Any:
    return current_app.extensions["dashboard_runner"]


def _monitor() -> Any:
    return current_app.extensions["dashboard_monitor"]


def _request_payload() -> dict[str, Any]:
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        return payload if isinstance(payload, dict) else {}
    payload: dict[str, Any] = {}
    for key in request.form:
        values = request.form.getlist(key)
        payload[key] = values if len(values) > 1 else values[0]
    return payload


def _scalar_payload(payload: dict[str, Any]) -> dict[str, Any]:
    scalars: dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, list):
            scalars[key] = value[0] if value else ""
        else:
            scalars[key] = value
    return scalars


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _require_text(value: Any, field_name: str) -> str:
    text = _clean_text(value)
    if not text:
        raise ValueError(f"{field_name} is required.")
    return text


def _require_list(payload: dict[str, Any], *keys: str) -> list[str]:
    values = _parse_list(payload, *keys)
    if not values:
        raise ValueError(f"{keys[0]} is required.")
    return values


def _parse_list(payload: dict[str, Any], *keys: str) -> list[str]:
    values: list[str] = []
    for key in keys:
        raw = payload.get(key)
        if raw is None:
            continue
        if isinstance(raw, list):
            raw_items = raw
        else:
            raw_items = [raw]
        for item in raw_items:
            if item is None:
                continue
            for part in _SPLIT_LIST_RE.split(str(item)):
                text = part.strip()
                if text:
                    values.append(text)
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value in seen:
            continue
        deduped.append(value)
        seen.add(value)
    return deduped


def _validate_real_source(*, profile: str, event_source: str) -> None:
    if event_source == "real" and profile != "intraday_real_canary":
        raise ValueError("event_source=real is only available with profile intraday_real_canary.")
