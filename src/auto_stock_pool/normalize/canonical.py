from __future__ import annotations

from auto_stock_pool.domain.models import (
    AnnouncementEvent,
    CapitalSnapshot,
    FundamentalSnapshot,
    MarketSnapshot,
    SecondaryVerificationRecord,
    SecurityMaster,
)


def _parse_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _parse_float(value: object | None) -> float | None:
    if value in (None, ""):
        return None
    return float(value)


def normalize_security_master(rows: list[dict]) -> list[SecurityMaster]:
    normalized: list[SecurityMaster] = []
    for row in rows:
        normalized.append(
            SecurityMaster(
                symbol=row["symbol"],
                exchange=row["exchange"],
                board=row["board"],
                is_st=_parse_bool(row.get("is_st")),
                is_suspended=_parse_bool(row.get("is_suspended")),
                listing_date=row.get("listing_date", ""),
                industry_tags=[tag for tag in row.get("industry_tags", "").split("|") if tag],
                tradable_flag=not _parse_bool(row.get("is_suspended")),
                name=row.get("name", ""),
            )
        )
    return normalized


def normalize_announcements(rows: list[dict]) -> list[AnnouncementEvent]:
    return [
        AnnouncementEvent(
            symbol=row["symbol"],
            announcement_type=row["announcement_type"],
            publish_ts=row["publish_ts"],
            report_period=row["report_period"],
            headline=row.get("headline", ""),
            source=row.get("source", ""),
            raw_ref=row.get("raw_ref", row.get("announcement_id", "")),
            effective_trade_date=row.get("effective_trade_date", row["publish_ts"][:10]),
        )
        for row in rows
    ]


def normalize_fundamentals(rows: list[dict]) -> list[FundamentalSnapshot]:
    return [
        FundamentalSnapshot(
            symbol=row["symbol"],
            as_of_date=row["as_of_date"],
            net_profit_yoy_lower=float(row["net_profit_yoy_lower"]),
            growth_reason_tags=[tag for tag in row.get("growth_reason_tags", "").split("|") if tag],
            revenue_trend_score=float(row.get("revenue_trend_score", 0.0)),
            profit_quality_flags=[tag for tag in row.get("profit_quality_flags", "").split("|") if tag],
            source=row.get("source", ""),
            confidence=float(row.get("confidence", 1.0)),
            raw_ref=row.get("raw_ref", ""),
        )
        for row in rows
    ]


def normalize_market(rows: list[dict]) -> list[MarketSnapshot]:
    return [
        MarketSnapshot(
            symbol=row["symbol"],
            trade_date=row["trade_date"],
            open=float(row["open"]),
            high=float(row["high"]),
            low=float(row["low"]),
            close=float(row["close"]),
            volume=float(row["volume"]),
            amount=float(row["amount"]),
            adj_type=row.get("adj_type", "none"),
            source=row.get("source", ""),
        )
        for row in rows
    ]


def normalize_capital(rows: list[dict]) -> list[CapitalSnapshot]:
    return [
        CapitalSnapshot(
            symbol=row["symbol"],
            trade_date=row["trade_date"],
            volume_ratio=_parse_float(row.get("volume_ratio")),
            turnover_pct=_parse_float(row.get("turnover_pct")),
            net_main_inflow_5d=_parse_float(row.get("net_main_inflow_5d")),
            northbound_net_buy_5d=_parse_float(row.get("northbound_net_buy_5d")),
            price_change_pct=_parse_float(row.get("price_change_pct")),
            source=row.get("source", ""),
            source_group=row.get("source_group", ""),
            is_verified=_parse_bool(row.get("is_verified")),
        )
        for row in rows
    ]


def normalize_verifications(rows: list[dict], candidate_run_id: str) -> list[SecondaryVerificationRecord]:
    normalized: list[SecondaryVerificationRecord] = []
    for row in rows:
        verified_fields = {
            "price_up_with_volume": _parse_bool(row.get("price_up_with_volume")),
            "volume_ratio_value": _parse_float(row.get("volume_ratio_value")),
            "turnover_rate_value": _parse_float(row.get("turnover_rate_value")),
            "main_force_net_inflow_5d": _parse_float(row.get("main_force_net_inflow_5d")),
            "northbound_holding_change_5d": _parse_float(row.get("northbound_holding_change_5d")),
            "capital_field_source_confidence": _parse_float(row.get("capital_field_source_confidence")),
            "close_value": _parse_float(row.get("close_value")),
            "ma_5": _parse_float(row.get("ma_5")),
            "ma_10": _parse_float(row.get("ma_10")),
            "ma_20": _parse_float(row.get("ma_20")),
            "ma_bullish_alignment": _parse_bool(row.get("ma_bullish_alignment")),
            "breakout_platform_flag": _parse_bool(row.get("breakout_platform_flag")),
            "breakout_confirmed_by_volume": _parse_bool(row.get("breakout_confirmed_by_volume")),
            "consecutive_large_gain_days": int(float(row.get("consecutive_large_gain_days", 0))),
            "technical_field_source_confidence": _parse_float(row.get("technical_field_source_confidence")),
        }
        normalized.append(
            SecondaryVerificationRecord(
                candidate_run_id=candidate_run_id,
                instrument_id=row["symbol"],
                selection_trade_date=row["selection_trade_date"],
                verification_session_date=row["verification_session_date"],
                status=row.get("status", "pending"),
                reason_codes=[code for code in row.get("reason_codes", "").split("|") if code],
                verified_fields=verified_fields,
                verification_source_group=row.get("verification_source_group", ""),
            )
        )
    return normalized
