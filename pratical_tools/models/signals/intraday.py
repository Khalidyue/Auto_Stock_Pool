"""Intraday alert and board-state rules."""

from __future__ import annotations

from collections.abc import Iterable

from pratical_tools.types import AlertEvent, BoardStateAssessment, IntradayBar, IntradaySnapshot


def assess_board_state(bars: list[IntradayBar], config: dict[str, object]) -> BoardStateAssessment:
    """Approximate open-board and reseal behavior from minute bars."""

    if not bars:
        return BoardStateAssessment(
            state="unknown",
            is_approximate=True,
            note="No intraday bars available for approximation.",
        )
    highest = max(bar.high for bar in bars)
    latest = bars[-1].last_price
    if highest <= 0:
        return BoardStateAssessment("unknown", True, "Highest price is not positive.")
    retrace_pct = ((highest - latest) / highest) * 100.0
    open_threshold = float(config.get("board_open_retrace_pct", 2.0))
    reseal_tolerance = float(config.get("board_reseal_tolerance_pct", 0.4))
    if retrace_pct >= open_threshold:
        return BoardStateAssessment(
            state="open_board_candidate",
            is_approximate=True,
            note="Approximation from minute pullback after session high.",
        )
    if retrace_pct <= reseal_tolerance and len(bars) >= 2:
        prior_low = min(bar.low for bar in bars[-min(5, len(bars)) :])
        if prior_low < highest:
            return BoardStateAssessment(
                state="reseal_candidate",
                is_approximate=True,
                note="Approximation from recovering back near session high.",
            )
    return BoardStateAssessment(
        state="stable",
        is_approximate=True,
        note="Minute bars do not suggest open-board or reseal behavior.",
    )


def build_alerts(
    current_snapshots: Iterable[IntradaySnapshot],
    previous_snapshots: dict[str, IntradaySnapshot],
    config: dict[str, object],
) -> list[AlertEvent]:
    """Generate a lightweight alert event stream from snapshot deltas."""

    alerts: list[AlertEvent] = []
    watch_threshold = float(config.get("price_vs_vwap_watch_pct", 0.1))
    trigger_threshold = float(config.get("price_vs_vwap_trigger_pct", 0.8))
    stale_after_seconds = int(config.get("stale_after_seconds", 180))

    for snapshot in current_snapshots:
        previous = previous_snapshots.get(snapshot.symbol)
        if snapshot.price_vs_vwap >= trigger_threshold and snapshot.local_breakout:
            alerts.append(
                AlertEvent(
                    symbol=snapshot.symbol,
                    ts=snapshot.ts,
                    level="trigger",
                    event_type="local_breakout_confirmed",
                    message=f"{snapshot.symbol} broke above local range and is holding above VWAP.",
                    evidence={
                        "price_vs_vwap": snapshot.price_vs_vwap,
                        "local_breakout": snapshot.local_breakout,
                        "board_state": snapshot.board_state.to_dict(),
                    },
                )
            )
        elif snapshot.price_vs_vwap >= watch_threshold:
            alerts.append(
                AlertEvent(
                    symbol=snapshot.symbol,
                    ts=snapshot.ts,
                    level="watch",
                    event_type="vwap_strength",
                    message=f"{snapshot.symbol} is trading above VWAP with improving intraday posture.",
                    evidence={
                        "price_vs_vwap": snapshot.price_vs_vwap,
                        "local_breakout": snapshot.local_breakout,
                    },
                )
            )
        if snapshot.board_state.state != "stable":
            alerts.append(
                AlertEvent(
                    symbol=snapshot.symbol,
                    ts=snapshot.ts,
                    level="info",
                    event_type="board_state_approximation",
                    message=f"{snapshot.symbol} board-state approximation: {snapshot.board_state.state}.",
                    evidence=snapshot.board_state.to_dict(),
                )
            )
        if previous and previous.board_state.state != snapshot.board_state.state:
            alerts.append(
                AlertEvent(
                    symbol=snapshot.symbol,
                    ts=snapshot.ts,
                    level="info",
                    event_type="board_state_changed",
                    message=f"{snapshot.symbol} board-state approximation changed from {previous.board_state.state} to {snapshot.board_state.state}.",
                    evidence={
                        "previous_state": previous.board_state.state,
                        "current_state": snapshot.board_state.state,
                    },
                )
            )
        if snapshot.price_vs_vwap < -watch_threshold:
            alerts.append(
                AlertEvent(
                    symbol=snapshot.symbol,
                    ts=snapshot.ts,
                    level="warning",
                    event_type="below_vwap",
                    message=f"{snapshot.symbol} fell back below VWAP.",
                    evidence={"price_vs_vwap": snapshot.price_vs_vwap},
                )
            )
        evidence_ts = snapshot.ts
        if evidence_ts.endswith("+08:00"):
            # The actual freshness check runs in the service. This constant is recorded here for visibility.
            stale_marker = stale_after_seconds
            if stale_marker > 0:
                pass
    return alerts
