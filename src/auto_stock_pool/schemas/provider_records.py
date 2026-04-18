from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from auto_stock_pool.providers.models import ProviderDataError


REQUIRED_FIELDS: dict[str, set[str]] = {
    "calendar": {"trade_date"},
    "universe": {"symbol", "exchange", "board"},
    "announcements": {"symbol", "announcement_type", "publish_ts", "report_period"},
    "fundamentals": {"symbol", "as_of_date", "report_period", "net_profit_yoy_lower"},
    "market_bars": {"symbol", "trade_date", "open", "high", "low", "close", "volume", "amount"},
    "capital_flow": {"symbol", "trade_date"},
    "northbound": {"symbol", "trade_date"},
    "verification_import": {"symbol", "selection_trade_date", "verification_session_date"},
    "intraday_events": {"symbol", "trade_date", "event_time", "last_price"},
}


def get_required_fields(capability: str) -> set[str]:
    return REQUIRED_FIELDS.get(capability, set())


def _extract(record: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        current: Any = record
        found = True
        for part in key.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
                continue
            found = False
            break
        if found:
            return current
    return None


def _normalize_symbol(value: Any) -> str:
    text = str(value or "").strip().upper()
    if not text:
        return ""
    if "." in text:
        return text.replace("SH.", "SSE.").replace("SZ.", "SZSE.").replace("BJ.", "BSE.")
    if text.startswith(("600", "601", "603", "605", "688", "689")):
        return f"SSE.{text}"
    if text.startswith(("000", "001", "002", "003", "300", "301")):
        return f"SZSE.{text}"
    if text.startswith(("430", "831", "832", "833", "834", "835", "836", "837", "838")):
        return f"BSE.{text}"
    return text


def _as_date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) >= 10:
        text = text[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return text


def _as_timestamp(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) == 10:
        return f"{_as_date(text)}T15:00:00"
    if " " in text:
        return text.replace(" ", "T")
    return text


def _as_float(value: Any) -> float | None:
    if value in (None, "", "None", "null"):
        return None
    return float(value)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def _as_tags(value: Any) -> str:
    if isinstance(value, list):
        return "|".join(str(item).strip() for item in value if str(item).strip())
    return str(value or "").strip()


def _split_raw_csv(record: dict[str, Any]) -> list[str]:
    raw = _extract(record, "raw")
    if raw is None:
        return []
    return [part.strip() for part in str(raw).split(",")]


def _canonical_announcement(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    publish_ts = _as_timestamp(_extract(record, "publish_ts"))
    return {
        "announcement_id": str(_extract(record, "announcement_id", "raw_ref", "id") or ""),
        "symbol": _normalize_symbol(_extract(record, "symbol")),
        "announcement_type": str(_extract(record, "announcement_type") or ""),
        "publish_ts": publish_ts,
        "report_period": str(_extract(record, "report_period") or ""),
        "headline": str(_extract(record, "headline", "title") or ""),
        "source": str(_extract(record, "source") or provider_name),
        "raw_ref": str(_extract(record, "raw_ref", "announcement_id", "id") or ""),
        "effective_trade_date": str(_extract(record, "effective_trade_date") or publish_ts[:10]),
    }


def _eastmoney_announcement(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    publish_ts = _as_timestamp(_extract(record, "NOTICE_DATE", "publishTime", "publishDate"))
    return {
        "announcement_id": str(_extract(record, "ART_CODE", "announcementId", "infoCode") or ""),
        "symbol": _normalize_symbol(_extract(record, "SECURITY_CODE", "code")),
        "announcement_type": str(_extract(record, "NOTICE_TYPE", "noticeType") or "earnings_forecast"),
        "publish_ts": publish_ts,
        "report_period": str(_extract(record, "REPORT_DATE", "reportDate", "report_period") or ""),
        "headline": str(_extract(record, "TITLE", "title") or ""),
        "source": provider_name,
        "raw_ref": str(_extract(record, "ART_CODE", "infoCode", "announcementId") or ""),
        "effective_trade_date": str(_extract(record, "EFFECTIVE_DATE", "tradeDate") or publish_ts[:10]),
    }


def _canonical_market(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    return {
        "symbol": _normalize_symbol(_extract(record, "symbol")),
        "trade_date": _as_date(_extract(record, "trade_date")),
        "open": _as_float(_extract(record, "open")) or 0.0,
        "high": _as_float(_extract(record, "high")) or 0.0,
        "low": _as_float(_extract(record, "low")) or 0.0,
        "close": _as_float(_extract(record, "close")) or 0.0,
        "volume": _as_float(_extract(record, "volume")) or 0.0,
        "amount": _as_float(_extract(record, "amount")) or 0.0,
        "adj_type": str(_extract(record, "adj_type") or "none"),
        "source": str(_extract(record, "source") or provider_name),
    }


def _generic_market(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    raw_parts = _split_raw_csv(record)
    return {
        "symbol": _normalize_symbol(_extract(record, "code", "symbol")),
        "trade_date": _as_date(_extract(record, "date", "trade_date") or (raw_parts[0] if len(raw_parts) > 0 else "")),
        "open": _as_float(_extract(record, "open", "f52") or (raw_parts[1] if len(raw_parts) > 1 else None)) or 0.0,
        "close": _as_float(_extract(record, "close", "f43") or (raw_parts[2] if len(raw_parts) > 2 else None)) or 0.0,
        "high": _as_float(_extract(record, "high", "f44") or (raw_parts[3] if len(raw_parts) > 3 else None)) or 0.0,
        "low": _as_float(_extract(record, "low", "f45") or (raw_parts[4] if len(raw_parts) > 4 else None)) or 0.0,
        "volume": _as_float(_extract(record, "volume", "f47") or (raw_parts[5] if len(raw_parts) > 5 else None)) or 0.0,
        "amount": _as_float(_extract(record, "amount", "f48") or (raw_parts[6] if len(raw_parts) > 6 else None)) or 0.0,
        "adj_type": str(_extract(record, "adj_type", "adjust") or "none"),
        "source": provider_name,
    }


def _canonical_capital(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    return {
        "symbol": _normalize_symbol(_extract(record, "symbol")),
        "trade_date": _as_date(_extract(record, "trade_date")),
        "volume_ratio": _as_float(_extract(record, "volume_ratio")),
        "turnover_pct": _as_float(_extract(record, "turnover_pct")),
        "net_main_inflow_5d": _as_float(_extract(record, "net_main_inflow_5d")),
        "northbound_net_buy_5d": _as_float(_extract(record, "northbound_net_buy_5d")),
        "price_change_pct": _as_float(_extract(record, "price_change_pct")),
        "source": str(_extract(record, "source") or provider_name),
        "source_group": str(_extract(record, "source_group") or provider_name),
        "is_verified": _as_bool(_extract(record, "is_verified")),
    }


def _eastmoney_capital(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    raw_parts = _split_raw_csv(record)
    return {
        "symbol": _normalize_symbol(_extract(record, "SECURITY_CODE", "code")),
        "trade_date": _as_date(_extract(record, "TRADE_DATE", "date") or (raw_parts[0] if len(raw_parts) > 0 else "")),
        "volume_ratio": _as_float(_extract(record, "VOLUME_RATIO", "volumeRatio") or (raw_parts[7] if len(raw_parts) > 7 else None)),
        "turnover_pct": _as_float(_extract(record, "TURNOVER_RATE", "turnoverRate") or (raw_parts[10] if len(raw_parts) > 10 else None)),
        "net_main_inflow_5d": _as_float(_extract(record, "MAIN_NET_INFLOW_5D", "mainNetInflow5d") or (raw_parts[1] if len(raw_parts) > 1 else None)),
        "northbound_net_buy_5d": _as_float(_extract(record, "NORTHBOUND_NET_BUY_5D", "northboundNetBuy5d")),
        "price_change_pct": _as_float(_extract(record, "CHANGE_PERCENT", "changePercent") or (raw_parts[8] if len(raw_parts) > 8 else None)),
        "source": provider_name,
        "source_group": provider_name,
        "is_verified": False,
    }


def _canonical_northbound(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    return {
        "symbol": _normalize_symbol(_extract(record, "symbol")),
        "trade_date": _as_date(_extract(record, "trade_date")),
        "northbound_net_buy_5d": _as_float(_extract(record, "northbound_net_buy_5d")),
        "northbound_holding_change_5d": _as_float(_extract(record, "northbound_holding_change_5d")),
        "source": str(_extract(record, "source") or provider_name),
        "source_group": str(_extract(record, "source_group") or provider_name),
    }


def _hkex_northbound(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    return {
        "symbol": _normalize_symbol(_extract(record, "stockCode", "code", "symbol")),
        "trade_date": _as_date(_extract(record, "tradeDate", "date")),
        "northbound_net_buy_5d": _as_float(_extract(record, "netBuyAmount5d", "northbound_net_buy_5d")),
        "northbound_holding_change_5d": _as_float(_extract(record, "holdingChange5d", "northbound_holding_change_5d")),
        "source": provider_name,
        "source_group": provider_name,
    }


def _canonical_intraday_event(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    event_time = _as_timestamp(_extract(record, "event_time", "timestamp"))
    trade_date = _as_date(_extract(record, "trade_date") or event_time[:10])
    reference_price = _as_float(_extract(record, "reference_price", "pre_close", "prev_close"))
    last_price = _as_float(_extract(record, "last_price", "close", "price")) or 0.0
    if reference_price is None:
        reference_price = last_price
    volume_ratio = _as_float(_extract(record, "volume_ratio"))
    turnover_pct = _as_float(_extract(record, "turnover_pct"))
    flow_strength = _as_float(_extract(record, "flow_strength"))
    breakout_confirmed = _extract(record, "breakout_confirmed")
    if breakout_confirmed in (None, ""):
        breakout_confirmed = last_price > reference_price * 1.02 and (volume_ratio or 0.0) >= 1.5
    return {
        "event_id": str(_extract(record, "event_id") or f"{_normalize_symbol(_extract(record, 'symbol'))}:{event_time}"),
        "symbol": _normalize_symbol(_extract(record, "symbol")),
        "trade_date": trade_date,
        "event_time": event_time,
        "ingest_time": _as_timestamp(_extract(record, "ingest_time")) or event_time,
        "event_type": str(_extract(record, "event_type") or "minute_bar"),
        "last_price": last_price,
        "reference_price": reference_price,
        "volume_ratio": volume_ratio,
        "turnover_pct": turnover_pct,
        "flow_strength": flow_strength,
        "breakout_confirmed": _as_bool(breakout_confirmed),
        "is_suspended": _as_bool(_extract(record, "is_suspended")),
        "source": str(_extract(record, "source") or provider_name),
        "source_refs": _extract(record, "source_refs") or [f"{provider_name}:{trade_date}:{event_time}"],
        "reason_codes": _extract(record, "reason_codes") or [],
        "attributes": _extract(record, "attributes") or {},
        "open": _as_float(_extract(record, "open", "attributes.open")),
        "high": _as_float(_extract(record, "high", "attributes.high")),
        "low": _as_float(_extract(record, "low", "attributes.low")),
        "amount": _as_float(_extract(record, "amount", "attributes.amount")),
        "volume": _as_float(_extract(record, "volume", "attributes.volume")),
    }


def _eastmoney_intraday_minute(record: dict[str, Any], provider_name: str) -> dict[str, Any]:
    raw_parts = _split_raw_csv(record)
    raw_time = _extract(record, "event_time", "timestamp", "time") or (raw_parts[0] if len(raw_parts) > 0 else "")
    event_time = _as_timestamp(raw_time)
    trade_date = _as_date(_extract(record, "trade_date") or event_time[:10])
    open_price = _as_float(_extract(record, "open") or (raw_parts[1] if len(raw_parts) > 1 else None)) or 0.0
    close_price = _as_float(_extract(record, "close") or (raw_parts[2] if len(raw_parts) > 2 else None)) or 0.0
    high_price = _as_float(_extract(record, "high") or (raw_parts[3] if len(raw_parts) > 3 else None)) or close_price
    low_price = _as_float(_extract(record, "low") or (raw_parts[4] if len(raw_parts) > 4 else None)) or close_price
    volume = _as_float(_extract(record, "volume") or (raw_parts[5] if len(raw_parts) > 5 else None)) or 0.0
    amount = _as_float(_extract(record, "amount") or (raw_parts[6] if len(raw_parts) > 6 else None)) or 0.0
    reference_price = _as_float(_extract(record, "pre_close", "reference_price", "prev_close"))
    if reference_price is None:
        reference_price = open_price or close_price
    turnover_pct = _as_float(_extract(record, "turnover_pct"))
    volume_ratio = _as_float(_extract(record, "volume_ratio"))
    if volume_ratio is None and volume:
        volume_ratio = round(volume / max(volume, 1.0), 4)
    flow_strength = _as_float(_extract(record, "flow_strength"))
    if flow_strength is None and reference_price:
        flow_strength = max(0.0, min(((close_price / reference_price) - 1.0) * 5.0, 1.0))
    breakout_confirmed = close_price >= max(open_price, high_price * 0.997) and (volume_ratio or 0.0) >= 1.2
    return {
        "event_id": str(_extract(record, "event_id") or f"{_normalize_symbol(_extract(record, 'symbol', 'code'))}:{event_time}"),
        "symbol": _normalize_symbol(_extract(record, "symbol", "code")),
        "trade_date": trade_date,
        "event_time": event_time,
        "ingest_time": _as_timestamp(_extract(record, "ingest_time")) or event_time,
        "event_type": "minute_bar",
        "last_price": close_price,
        "reference_price": reference_price,
        "volume_ratio": volume_ratio,
        "turnover_pct": turnover_pct or 0.0,
        "flow_strength": flow_strength or 0.0,
        "breakout_confirmed": breakout_confirmed,
        "is_suspended": _as_bool(_extract(record, "is_suspended")),
        "source": provider_name,
        "source_refs": [f"{provider_name}:{trade_date}:{event_time}"],
        "reason_codes": _extract(record, "reason_codes") or [],
        "attributes": _extract(record, "attributes") or {},
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "amount": amount,
        "volume": volume,
    }


def _canonical_passthrough(record: dict[str, Any], provider_name: str, capability: str) -> dict[str, Any]:
    mapped = dict(record)
    if capability in {"universe", "fundamentals", "verification_import", "calendar"}:
        if "symbol" in mapped:
            mapped["symbol"] = _normalize_symbol(mapped["symbol"])
        if "trade_date" in mapped:
            mapped["trade_date"] = _as_date(mapped["trade_date"])
        if "publish_ts" in mapped:
            mapped["publish_ts"] = _as_timestamp(mapped["publish_ts"])
        if "industry_tags" in mapped:
            mapped["industry_tags"] = _as_tags(mapped["industry_tags"])
        return mapped
    return dict(record)


SCHEMA_MAPPERS: dict[str, Callable[[dict[str, Any], str], dict[str, Any]]] = {
    "canonical_announcements_v1": _canonical_announcement,
    "eastmoney_announcements_v1": _eastmoney_announcement,
    "canonical_market_bars_v1": _canonical_market,
    "eastmoney_market_bars_v1": _generic_market,
    "akshare_market_bars_v1": _generic_market,
    "canonical_capital_flow_v1": _canonical_capital,
    "eastmoney_capital_flow_v1": _eastmoney_capital,
    "canonical_northbound_v1": _canonical_northbound,
    "hkex_northbound_v1": _hkex_northbound,
    "canonical_intraday_events_v1": _canonical_intraday_event,
    "eastmoney_intraday_minute_v1": _eastmoney_intraday_minute,
}


def map_provider_rows(
    capability: str,
    rows: list[dict[str, Any]],
    *,
    schema_name: str,
    provider_name: str,
) -> list[dict[str, Any]]:
    mapper = SCHEMA_MAPPERS.get(schema_name)
    if mapper is None:
        mapped = [_canonical_passthrough(row, provider_name, capability) for row in rows]
    else:
        mapped = [mapper(row, provider_name) for row in rows]
    _validate(capability, mapped)
    return mapped


def _validate(capability: str, rows: list[dict[str, Any]]) -> None:
    required = get_required_fields(capability)
    missing_examples: list[str] = []
    for index, row in enumerate(rows):
        missing = sorted(field for field in required if row.get(field) in (None, ""))
        if missing:
            missing_examples.append(f"row#{index}:{','.join(missing)}")
            continue
        if capability == "market_bars" and row["low"] > row["high"]:
            raise ProviderDataError("Market bar low cannot be greater than high.")
        if capability == "capital_flow":
            volume_ratio = row.get("volume_ratio")
            if volume_ratio is not None and volume_ratio < 0:
                raise ProviderDataError("Capital flow volume_ratio cannot be negative.")
        if capability == "intraday_events":
            if row["last_price"] <= 0:
                raise ProviderDataError("Intraday event last_price must be positive.")
    if missing_examples:
        raise ProviderDataError(
            f"{capability} rows missing required fields: {'; '.join(missing_examples[:3])}"
        )
