"""Minimal PySide6 desktop application."""

from __future__ import annotations

from typing import Any

from pratical_tools.configuration import DataMode, load_app_config
from pratical_tools.exceptions import DependencyMissingError
from pratical_tools.intraday_service import IntradayService
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.premarket_service import PremarketService
from pratical_tools.ui.state.store import UiState
from pratical_tools.ui.widgets.tables import safe_set_table_items


def run_ui(*, base_dir: str, data_mode: DataMode, trade_date: str) -> int:
    """Launch the desktop application."""

    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError as exc:
        raise DependencyMissingError("PySide6 is required to launch the desktop UI.") from exc

    config = load_app_config(base_dir)
    gateway = MarketDataGateway(config, data_mode)
    premarket_service = PremarketService(config, data_mode, gateway=gateway)
    intraday_service = IntradayService(config, data_mode, gateway=gateway)
    state = UiState(data_mode=data_mode.value)

    app = QtWidgets.QApplication([])
    window = QtWidgets.QMainWindow()
    window.setWindowTitle("pratical_tools")
    tabs = QtWidgets.QTabWidget()
    window.setCentralWidget(tabs)

    candidate_table = _build_candidate_table(QtWidgets)
    monitor_table = _build_monitor_table(QtWidgets)
    detail_widget = _build_detail_widget(QtWidgets)
    alerts_table = _build_alert_table(QtWidgets)

    tabs.addTab(candidate_table, "Premarket")
    tabs.addTab(monitor_table, "Intraday")
    tabs.addTab(detail_widget, "Detail")
    tabs.addTab(alerts_table, "Alerts")

    def refresh() -> None:
        premarket_result = premarket_service.run(
            trade_date,
            symbol_limit=int(config.premarket.get("ui_symbol_limit", 10)),
            artifact_namespace="ui/premarket",
        )
        intraday_result = intraday_service.monitor_once(
            symbols=list(config.watchlists.get("default_watchlist", [])),
            trade_date=trade_date,
            artifact_namespace="ui/intraday",
        )
        state.premarket_candidates = premarket_result.candidates
        state.intraday_snapshots = intraday_result.snapshots
        state.alerts = intraday_result.alerts
        state.last_fetch_time = trade_date
        _render_candidates(candidate_table, premarket_result.candidates)
        _render_snapshots(monitor_table, intraday_result.snapshots)
        _render_alerts(alerts_table, intraday_result.alerts)
        _render_detail(detail_widget, intraday_result.snapshots, intraday_result.alerts)

    timer = QtCore.QTimer()
    timer.setInterval(int(config.intraday.get("ui_refresh_seconds", 5)) * 1000)
    timer.timeout.connect(refresh)
    refresh()
    timer.start()

    window.resize(1200, 780)
    window.show()
    return app.exec()


def _build_candidate_table(QtWidgets: Any) -> Any:
    table = QtWidgets.QTableWidget()
    table.setColumnCount(7)
    table.setHorizontalHeaderLabels(["Rank", "Symbol", "Sector", "Perf", "Tech", "Cap", "Total"])
    table.horizontalHeader().setStretchLastSection(True)
    return table


def _build_monitor_table(QtWidgets: Any) -> Any:
    table = QtWidgets.QTableWidget()
    table.setColumnCount(7)
    table.setHorizontalHeaderLabels(["Symbol", "Time", "Last", "VWAP", "Vs VWAP", "Breakout", "Board State"])
    table.horizontalHeader().setStretchLastSection(True)
    return table


def _build_alert_table(QtWidgets: Any) -> Any:
    table = QtWidgets.QTableWidget()
    table.setColumnCount(5)
    table.setHorizontalHeaderLabels(["Symbol", "Time", "Level", "Type", "Message"])
    table.horizontalHeader().setStretchLastSection(True)
    return table


def _build_detail_widget(QtWidgets: Any) -> Any:
    widget = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(widget)
    info = QtWidgets.QLabel("Select a symbol from the intraday table in a later iteration of the UI.")
    layout.addWidget(info)
    try:
        import pyqtgraph as pg
    except ImportError:
        layout.addWidget(QtWidgets.QLabel("pyqtgraph is not installed; chart rendering is disabled."))
    else:
        plot = pg.PlotWidget()
        plot.setBackground("w")
        plot.showGrid(x=True, y=True, alpha=0.2)
        layout.addWidget(plot)
        widget._plot = plot  # type: ignore[attr-defined]
    widget._info = info  # type: ignore[attr-defined]
    return widget


def _render_candidates(table: Any, candidates: list[object]) -> None:
    rows = [
        [
            str(candidate.rank or "-"),
            candidate.symbol,
            candidate.sector,
            f"{candidate.performance_score:.2f}",
            f"{candidate.technical_score:.2f}",
            f"{candidate.capital_score:.2f}",
            f"{candidate.total_score:.2f}",
        ]
        for candidate in candidates
    ]
    safe_set_table_items(table, rows)


def _render_snapshots(table: Any, snapshots: list[object]) -> None:
    rows = [
        [
            snapshot.symbol,
            snapshot.ts,
            f"{snapshot.last_price:.2f}",
            f"{snapshot.vwap:.2f}",
            f"{snapshot.price_vs_vwap:.2f}",
            "Y" if snapshot.local_breakout else "N",
            snapshot.board_state.state,
        ]
        for snapshot in snapshots
    ]
    safe_set_table_items(table, rows)


def _render_alerts(table: Any, alerts: list[object]) -> None:
    rows = [
        [
            alert.symbol,
            alert.ts,
            alert.level,
            alert.event_type,
            alert.message,
        ]
        for alert in alerts
    ]
    safe_set_table_items(table, rows)


def _render_detail(widget: Any, snapshots: list[object], alerts: list[object]) -> None:
    if not snapshots:
        widget._info.setText("No intraday snapshots loaded.")  # type: ignore[attr-defined]
        return
    latest = snapshots[0]
    widget._info.setText(
        f"{latest.symbol} last={latest.last_price:.2f} vwap={latest.vwap:.2f} board={latest.board_state.state} alerts={len(alerts)}"
    )  # type: ignore[attr-defined]
    plot = getattr(widget, "_plot", None)
    if plot is None:
        return
    plot.clear()
    x_values = list(range(len(snapshots)))
    price_values = [snapshot.last_price for snapshot in snapshots]
    vwap_values = [snapshot.vwap for snapshot in snapshots]
    plot.plot(x_values, price_values, pen="b", symbol="o")
    plot.plot(x_values, vwap_values, pen="r")
