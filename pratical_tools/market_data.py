"""Thin data gateway for fixture, Tushare, and AKShare paths."""

from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from pratical_tools.configuration import AppConfig, DataMode
from pratical_tools.exceptions import DataAccessError, DependencyMissingError, PermissionDeniedError
from pratical_tools.models.indicators.intraday import compute_local_breakout, compute_vwap
from pratical_tools.models.signals.intraday import assess_board_state
from pratical_tools.types import (
    CapitalSnapshot,
    DailyBar,
    FinancialSnapshot,
    IntradayBar,
    IntradaySnapshot,
    SectorMembership,
    SecurityRecord,
)


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_json_rows(path: Path) -> list[dict[str, Any]]:
    return list(json.loads(path.read_text(encoding="utf-8")))


def _read_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def _as_internal_symbol(value: str) -> str:
    text = str(value).strip()
    if not text:
        return text
    if "." in text:
        left, right = text.split(".", 1)
        if left.upper() in {"SSE", "SZSE"}:
            suffix = "SH" if left.upper() == "SSE" else "SZ"
            return f"{right}.{suffix}"
        if right.upper() in {"SH", "SZ"}:
            return f"{left}.{right.upper()}"
    return text


def _normalize_pct(value: Any) -> float | None:
    if value in ("", None):
        return None
    number = float(value)
    if abs(number) <= 1.0:
        return number * 100.0
    return number


def _clean_name(value: Any) -> str:
    return str(value or "").replace("?", "").strip()


class MarketDataGateway:
    """Single point for loading and normalizing market data."""

    def __init__(self, config: AppConfig, data_mode: DataMode) -> None:
        self.config = config
        self.data_mode = data_mode
        self._security_cache: dict[str, SecurityRecord] | None = None

    def load_security_master(self, symbols: list[str] | None = None) -> list[SecurityRecord]:
        """Load security metadata for filtering and display."""

        if self.data_mode in {DataMode.FIXTURE, DataMode.REAL_AKSHARE}:
            rows = _read_csv_rows(self._fixture_path("universe_path"))
            records = [
                SecurityRecord(
                    symbol=_as_internal_symbol(row["symbol"]),
                    name=_clean_name(row.get("name")),
                    exchange=row.get("exchange", ""),
                    board=row.get("board", ""),
                    is_st=str(row.get("is_st", "")).lower() == "true",
                    is_suspended=str(row.get("is_suspended", "")).lower() == "true",
                    listing_date=row.get("listing_date", ""),
                    industry_hint=(row.get("industry_tags", "").split("|")[0] if row.get("industry_tags") else ""),
                    concept_hints=[item for item in row.get("industry_tags", "").split("|") if item],
                )
                for row in rows
            ]
        else:
            records = self._load_tushare_security_master()
        if symbols:
            allowed = set(symbols)
            records = [record for record in records if record.symbol in allowed]
        self._security_cache = {record.symbol: record for record in records}
        return records

    def load_sector_membership(self, symbols: list[str] | None = None) -> list[SectorMembership]:
        """Load industry, concept, and custom sectors."""

        memberships: list[SectorMembership] = []
        security_map = {item.symbol: item for item in self.load_security_master(symbols)}
        for symbol, security in security_map.items():
            if security.industry_hint:
                memberships.append(
                    SectorMembership(
                        symbol=symbol,
                        sector_type="industry",
                        sector_name=security.industry_hint,
                        is_custom=False,
                        source="security_master",
                    )
                )

        for sector_name, members in self.config.sectors.get("concepts", {}).items():
            for symbol in members or []:
                internal_symbol = _as_internal_symbol(symbol)
                if symbols and internal_symbol not in security_map:
                    continue
                memberships.append(
                    SectorMembership(
                        symbol=internal_symbol,
                        sector_type="concept",
                        sector_name=sector_name,
                        is_custom=False,
                        source="config",
                    )
                )
        for sector_name, members in self.config.sectors.get("custom", {}).items():
            for symbol in members or []:
                internal_symbol = _as_internal_symbol(symbol)
                if symbols and internal_symbol not in security_map:
                    continue
                memberships.append(
                    SectorMembership(
                        symbol=internal_symbol,
                        sector_type="custom",
                        sector_name=sector_name,
                        is_custom=True,
                        source="config",
                    )
                )
        return memberships

    def load_daily_bars(self, symbols: list[str], end_date: str, lookback_days: int = 40) -> list[DailyBar]:
        """Load and normalize daily bars."""

        if self.data_mode in {DataMode.FIXTURE, DataMode.REAL_AKSHARE}:
            bars = self._load_fixture_daily_bars(symbols, end_date, lookback_days)
        else:
            bars = self._load_tushare_daily_bars(symbols, end_date, lookback_days)
        if not bars:
            raise DataAccessError("No daily bars were loaded after normalization.")
        return bars

    def load_capital_snapshots(self, symbols: list[str], trade_date: str) -> list[CapitalSnapshot]:
        """Load premarket capital snapshots."""

        if self.data_mode in {DataMode.FIXTURE, DataMode.REAL_AKSHARE}:
            return self._load_fixture_capital_snapshots(symbols, trade_date)
        daily_bars = self._load_tushare_daily_bars(symbols, trade_date, 5)
        latest_by_symbol: dict[str, DailyBar] = {}
        for bar in daily_bars:
            if bar.date == trade_date:
                latest_by_symbol[bar.symbol] = bar
        snapshots: list[CapitalSnapshot] = []
        for symbol in symbols:
            bar = latest_by_symbol.get(symbol)
            snapshots.append(
                CapitalSnapshot(
                    symbol=symbol,
                    date=trade_date,
                    volume_ratio=bar.volume_ratio if bar else None,
                    turnover_rate=bar.turnover_rate if bar else None,
                    net_main_inflow_5d=None,
                    northbound_net_buy_5d=None,
                    pct_chg=bar.pct_chg if bar else None,
                    source="tushare:daily_basic",
                    is_low_confidence=True,
                )
            )
        return snapshots

    def load_financial_snapshots(self, symbols: list[str], trade_date: str) -> list[FinancialSnapshot]:
        """Load financial/performance snapshots with fail-closed missing markers."""

        if self.data_mode in {DataMode.FIXTURE, DataMode.REAL_AKSHARE}:
            rows = _read_json_rows(self._fixture_path("fundamentals_path"))
            by_symbol = { _as_internal_symbol(row["symbol"]): row for row in rows }
            snapshots: list[FinancialSnapshot] = []
            for symbol in symbols:
                row = by_symbol.get(symbol)
                if row is None:
                    snapshots.append(
                        FinancialSnapshot(
                            symbol=symbol,
                            report_date=trade_date,
                            net_profit_yoy=None,
                            revenue_yoy=None,
                            source="fixture_missing",
                            is_missing=True,
                            profit_quality_flags=[],
                        )
                    )
                    continue
                snapshots.append(
                    FinancialSnapshot(
                        symbol=symbol,
                        report_date=str(row.get("as_of_date") or row.get("report_period") or trade_date),
                        net_profit_yoy=_normalize_pct(row.get("net_profit_yoy_lower")),
                        revenue_yoy=(
                            _normalize_pct(row.get("revenue_yoy"))
                            if row.get("revenue_yoy") not in ("", None)
                            else (float(row["revenue_trend_score"]) if row.get("revenue_trend_score") not in ("", None) else None)
                        ),
                        source=str(row.get("source", "fixture")),
                        is_missing=False,
                        profit_quality_flags=[flag for flag in str(row.get("profit_quality_flags", "")).split("|") if flag],
                    )
                )
            return snapshots
        return self._load_tushare_financial_snapshots(symbols, trade_date)

    def load_watchlist_intraday(
        self,
        symbols: list[str],
        trade_date: str | None = None,
        iteration: int | None = None,
    ) -> list[IntradayBar]:
        """Load minute bars for a small watchlist."""

        if self.data_mode in {DataMode.FIXTURE, DataMode.REAL_TUSHARE}:
            return self._load_fixture_intraday(symbols, trade_date or date.today().isoformat(), iteration)
        return self._load_akshare_intraday(symbols, trade_date or date.today().isoformat())

    def build_intraday_snapshots(self, bars: list[IntradayBar]) -> list[IntradaySnapshot]:
        """Convert minute bars into current intraday snapshots."""

        grouped: dict[str, list[IntradayBar]] = defaultdict(list)
        for bar in bars:
            grouped[bar.symbol].append(bar)
        snapshots: list[IntradaySnapshot] = []
        for symbol, symbol_bars in grouped.items():
            symbol_bars.sort(key=lambda item: item.ts)
            latest = symbol_bars[-1]
            vwap = compute_vwap(symbol_bars)
            local_breakout, _ = compute_local_breakout(symbol_bars, int(self.config.intraday.get("local_breakout_lookback", 5)))
            price_vs_vwap = 0.0 if vwap == 0 else ((latest.last_price - vwap) / vwap) * 100.0
            snapshots.append(
                IntradaySnapshot(
                    symbol=symbol,
                    name=latest.name,
                    ts=latest.ts,
                    last_price=latest.last_price,
                    volume=sum(item.volume for item in symbol_bars),
                    amount=sum(item.amount for item in symbol_bars),
                    vwap=round(vwap, 4),
                    turnover_rate_intraday=latest.turnover_rate_intraday,
                    local_breakout=local_breakout,
                    board_state=assess_board_state(symbol_bars, self.config.intraday),
                    price_vs_vwap=round(price_vs_vwap, 4),
                )
            )
        snapshots.sort(key=lambda item: item.symbol)
        return snapshots

    def _fixture_path(self, key: str, trade_date: str | None = None) -> Path:
        fixture_config = self.config.data.get("fixture", {})
        template = str(fixture_config.get(key, ""))
        rendered = template.format(trade_date=(trade_date or "").replace("-", ""))
        return self.config.resolve(rendered)

    def _load_fixture_daily_bars(self, symbols: list[str], end_date: str, lookback_days: int) -> list[DailyBar]:
        market_rows = _read_csv_rows(self._fixture_path("market_path"))
        capital_rows = {
            (_as_internal_symbol(row["symbol"]), row["trade_date"]): row
            for row in _read_csv_rows(self._fixture_path("capital_path"))
        }
        security_map = {item.symbol: item for item in self.load_security_master(symbols)}
        start_date = (datetime.fromisoformat(end_date) - timedelta(days=lookback_days * 2)).date().isoformat()
        normalized: list[DailyBar] = []
        for row in market_rows:
            symbol = _as_internal_symbol(row["symbol"])
            if symbol not in security_map:
                continue
            trade_date = row["trade_date"]
            if not start_date <= trade_date <= end_date:
                continue
            capital = capital_rows.get((symbol, trade_date), {})
            normalized.append(
                DailyBar(
                    symbol=symbol,
                    name=security_map[symbol].name,
                    date=trade_date,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                    amount=float(row["amount"]),
                    pct_chg=_normalize_pct(capital.get("price_change_pct")) if capital else _pct_from_close(None, float(row["close"])),
                    turnover_rate=_normalize_pct(capital.get("turnover_pct")) if capital else None,
                    volume_ratio=float(capital["volume_ratio"]) if capital.get("volume_ratio") not in ("", None) else None,
                    source=str(row.get("source", "fixture")),
                )
            )
        normalized.sort(key=lambda item: (item.symbol, item.date))
        return normalized

    def _load_fixture_capital_snapshots(self, symbols: list[str], trade_date: str) -> list[CapitalSnapshot]:
        capital_rows = {
            _as_internal_symbol(row["symbol"]): row
            for row in _read_csv_rows(self._fixture_path("capital_path"))
            if row["trade_date"] == trade_date
        }
        northbound_rows = {
            _as_internal_symbol(row["symbol"]): row
            for row in _read_csv_rows(self._fixture_path("northbound_path"))
            if row["trade_date"] == trade_date
        }
        snapshots: list[CapitalSnapshot] = []
        for symbol in symbols:
            capital = capital_rows.get(symbol)
            northbound = northbound_rows.get(symbol)
            if capital is None:
                snapshots.append(
                    CapitalSnapshot(
                        symbol=symbol,
                        date=trade_date,
                        volume_ratio=None,
                        turnover_rate=None,
                        net_main_inflow_5d=None,
                        northbound_net_buy_5d=None,
                        pct_chg=None,
                        source="fixture_missing",
                    )
                )
                continue
            snapshots.append(
                CapitalSnapshot(
                    symbol=symbol,
                    date=trade_date,
                    volume_ratio=float(capital["volume_ratio"]) if capital.get("volume_ratio") not in ("", None) else None,
                    turnover_rate=_normalize_pct(capital.get("turnover_pct")),
                    net_main_inflow_5d=float(capital["net_main_inflow_5d"]) if capital.get("net_main_inflow_5d") not in ("", None) else None,
                    northbound_net_buy_5d=float(northbound["northbound_net_buy_5d"]) if northbound and northbound.get("northbound_net_buy_5d") not in ("", None) else None,
                    pct_chg=_normalize_pct(capital.get("price_change_pct")),
                    source="fixture_capital",
                    is_low_confidence=False,
                )
            )
        return snapshots

    def _load_fixture_intraday(self, symbols: list[str], trade_date: str, iteration: int | None) -> list[IntradayBar]:
        path = self._fixture_path("intraday_path", trade_date)
        rows = _read_jsonl_rows(path)
        rows = [row for row in rows if _as_internal_symbol(row["symbol"]) in set(symbols)]
        times = sorted({str(row["event_time"]) for row in rows})
        if iteration is not None and times:
            cutoff_index = min(max(iteration, 0), len(times) - 1)
            cutoff_ts = times[cutoff_index]
            rows = [row for row in rows if str(row["event_time"]) <= cutoff_ts]
        security_map = {item.symbol: item for item in self.load_security_master(symbols)}
        bars: list[IntradayBar] = []
        for row in rows:
            symbol = _as_internal_symbol(row["symbol"])
            security = security_map.get(symbol)
            bars.append(
                IntradayBar(
                    symbol=symbol,
                    name=security.name if security else symbol,
                    ts=str(row["event_time"]),
                    open=float(row.get("open", row["last_price"])),
                    high=float(row.get("high", row["last_price"])),
                    low=float(row.get("low", row["last_price"])),
                    last_price=float(row["last_price"]),
                    volume=float(row.get("volume", 0.0)),
                    amount=float(row.get("amount", 0.0)),
                    turnover_rate_intraday=_normalize_pct(row.get("turnover_pct")),
                    reference_price=float(row["reference_price"]) if row.get("reference_price") not in ("", None) else None,
                    source=str(row.get("source", "fixture_intraday")),
                )
            )
        bars.sort(key=lambda item: (item.symbol, item.ts))
        return bars

    def _load_tushare_security_master(self) -> list[SecurityRecord]:
        pro = self._tushare_client()
        try:
            frame = pro.stock_basic(exchange="", list_status="L", fields="ts_code,name,industry,market,list_date")
        except Exception as exc:
            raise _map_tushare_error(exc) from exc
        if frame is None or frame.empty:
            raise PermissionDeniedError("Tushare stock_basic returned no data; token or permission may be invalid.")
        records: list[SecurityRecord] = []
        for row in frame.to_dict("records"):
            symbol = _as_internal_symbol(row["ts_code"])
            market = str(row.get("market", "")).lower()
            board = "star" if "科创" in market else "chinext" if "创业" in market else "sz_main" if symbol.endswith(".SZ") else "sh_main"
            records.append(
                SecurityRecord(
                    symbol=symbol,
                    name=_clean_name(row.get("name")),
                    exchange="SZSE" if symbol.endswith(".SZ") else "SSE",
                    board=board,
                    listing_date=str(row.get("list_date", "")),
                    industry_hint=str(row.get("industry", "")),
                )
            )
        return records

    def _load_tushare_daily_bars(self, symbols: list[str], end_date: str, lookback_days: int) -> list[DailyBar]:
        pro = self._tushare_client()
        security_map = {item.symbol: item for item in self.load_security_master(symbols)}
        start_date = (datetime.fromisoformat(end_date) - timedelta(days=lookback_days * 3)).strftime("%Y%m%d")
        end_value = datetime.fromisoformat(end_date).strftime("%Y%m%d")
        bars: list[DailyBar] = []
        for symbol in symbols:
            ts_code = symbol
            try:
                daily = pro.daily(ts_code=ts_code, start_date=start_date, end_date=end_value)
                basic = pro.daily_basic(ts_code=ts_code, start_date=start_date, end_date=end_value, fields="ts_code,trade_date,turnover_rate,volume_ratio")
            except Exception as exc:
                raise _map_tushare_error(exc) from exc
            if daily is None or daily.empty:
                raise PermissionDeniedError(
                    f"Tushare daily returned no rows for {symbol}; token permission or date range may be invalid."
                )
            basic_map = {}
            if basic is not None and not basic.empty:
                basic_map = {str(row["trade_date"]): row for row in basic.to_dict("records")}
            for row in sorted(daily.to_dict("records"), key=lambda item: str(item["trade_date"])):
                trade_date = _yyyymmdd_to_iso(str(row["trade_date"]))
                basic_row = basic_map.get(str(row["trade_date"]), {})
                security = security_map.get(symbol)
                bars.append(
                    DailyBar(
                        symbol=symbol,
                        name=security.name if security else symbol,
                        date=trade_date,
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row.get("vol", row.get("volume", 0.0))),
                        amount=float(row.get("amount", 0.0)),
                        pct_chg=_normalize_pct(row.get("pct_chg")),
                        turnover_rate=_normalize_pct(basic_row.get("turnover_rate")),
                        volume_ratio=float(basic_row["volume_ratio"]) if basic_row.get("volume_ratio") not in ("", None) else None,
                        source="tushare",
                    )
                )
        bars.sort(key=lambda item: (item.symbol, item.date))
        return bars

    def _load_tushare_financial_snapshots(self, symbols: list[str], trade_date: str) -> list[FinancialSnapshot]:
        pro = self._tushare_client()
        snapshots: list[FinancialSnapshot] = []
        end_value = datetime.fromisoformat(trade_date).strftime("%Y%m%d")
        start_value = (datetime.fromisoformat(trade_date) - timedelta(days=400)).strftime("%Y%m%d")
        for symbol in symbols:
            try:
                frame = pro.fina_indicator(
                    ts_code=symbol,
                    start_date=start_value,
                    end_date=end_value,
                    fields="ts_code,end_date,dt_netprofit_yoy,q_dtprofit_yoy,or_yoy,tr_yoy",
                )
            except Exception as exc:
                raise _map_tushare_error(exc) from exc
            if frame is None or frame.empty:
                raise PermissionDeniedError(
                    f"Tushare fina_indicator returned no rows for {symbol}; token permission may be insufficient."
                )
            row = sorted(frame.to_dict("records"), key=lambda item: str(item.get("end_date", "")), reverse=True)[0]
            net_profit = row.get("dt_netprofit_yoy")
            if net_profit in ("", None):
                net_profit = row.get("q_dtprofit_yoy")
            revenue = row.get("or_yoy")
            if revenue in ("", None):
                revenue = row.get("tr_yoy")
            snapshots.append(
                FinancialSnapshot(
                    symbol=symbol,
                    report_date=_yyyymmdd_to_iso(str(row.get("end_date", end_value))),
                    net_profit_yoy=_normalize_pct(net_profit),
                    revenue_yoy=_normalize_pct(revenue),
                    source="tushare:fina_indicator",
                    is_missing=False if net_profit not in ("", None) else True,
                    profit_quality_flags=[],
                )
            )
        return snapshots

    def _load_akshare_intraday(self, symbols: list[str], trade_date: str) -> list[IntradayBar]:
        try:
            import akshare as ak
        except ImportError as exc:
            raise DependencyMissingError("AKShare is required for real_akshare or hybrid intraday mode.") from exc

        security_map = {item.symbol: item for item in self.load_security_master(symbols)}
        start_text = f"{trade_date} 09:30:00"
        end_text = f"{trade_date} 15:00:00"
        bars: list[IntradayBar] = []
        for symbol in symbols:
            market_symbol = symbol.split(".", 1)[0]
            try:
                frame = ak.stock_zh_a_hist_min_em(
                    symbol=market_symbol,
                    start_date=start_text,
                    end_date=end_text,
                    period=str(self.config.data.get("akshare", {}).get("intraday_period", "1")),
                    adjust="",
                )
            except Exception as exc:
                raise DataAccessError(f"AKShare intraday request failed for {symbol}: {exc}") from exc
            if frame is None or frame.empty:
                raise DataAccessError(
                    f"AKShare returned no intraday rows for {symbol} on {trade_date}; market may be closed or the symbol may be unsupported."
                )
            frame = frame.rename(
                columns={
                    "时间": "ts",
                    "开盘": "open",
                    "收盘": "close",
                    "最高": "high",
                    "最低": "low",
                    "成交量": "volume",
                    "成交额": "amount",
                    "换手率": "turnover_rate",
                }
            )
            for row in frame.to_dict("records"):
                if "ts" not in row:
                    raise DataAccessError("AKShare intraday columns changed; timestamp field is missing after normalization.")
                ts = _naive_cn_time_to_iso(str(row["ts"]))
                security = security_map.get(symbol)
                bars.append(
                    IntradayBar(
                        symbol=symbol,
                        name=security.name if security else symbol,
                        ts=ts,
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        last_price=float(row["close"]),
                        volume=float(row.get("volume", 0.0)),
                        amount=float(row.get("amount", 0.0)),
                        turnover_rate_intraday=_normalize_pct(row.get("turnover_rate")),
                        reference_price=None,
                        source="akshare",
                    )
                )
        bars.sort(key=lambda item: (item.symbol, item.ts))
        return bars

    def _tushare_client(self) -> Any:
        token_env = str(self.config.data.get("tushare", {}).get("token_env", "TUSHARE_TOKEN"))
        token = os.getenv(token_env, "").strip()
        if not token:
            raise PermissionDeniedError(f"Missing Tushare token. Set environment variable {token_env}.")
        try:
            import tushare as ts
        except ImportError as exc:
            raise DependencyMissingError("tushare is required for real_tushare or hybrid mode.") from exc
        ts.set_token(token)
        return ts.pro_api(token)


def _pct_from_close(previous_close: float | None, close_value: float) -> float | None:
    if previous_close is None or previous_close <= 0:
        return None
    return ((close_value - previous_close) / previous_close) * 100.0


def _yyyymmdd_to_iso(value: str) -> str:
    if len(value) != 8 or not value.isdigit():
        return value
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}"


def _naive_cn_time_to_iso(value: str) -> str:
    text = value.strip()
    if "T" in text:
        return text if text.endswith("+08:00") else f"{text}+08:00"
    return text.replace(" ", "T") + "+08:00"


def _map_tushare_error(exc: Exception) -> PermissionDeniedError | DataAccessError:
    message = str(exc)
    upper = message.upper()
    if "PERMISSION" in upper or "积分" in message or "TOKEN" in upper:
        return PermissionDeniedError(f"Tushare permission error: {message}")
    return DataAccessError(f"Tushare request failed: {message}")
