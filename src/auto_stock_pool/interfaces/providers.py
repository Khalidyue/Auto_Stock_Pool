from __future__ import annotations

from typing import Protocol


class TradingCalendarProvider(Protocol):
    def get_calendar(self, start_date: str, end_date: str, exchange: str = "A_SHARE") -> list[dict]: ...


class UniverseProvider(Protocol):
    def get_universe(self, as_of_date: str) -> list[dict]: ...


class MarketDataProvider(Protocol):
    def get_eod_bars(self, instruments: list[str], start_date: str, end_date: str, adjust_mode: str = "none") -> list[dict]: ...


class AnnouncementProvider(Protocol):
    def list_announcements(self, start_ts: str, end_ts: str, types: list[str] | None = None) -> list[dict]: ...

    def get_announcement_detail(self, announcement_id: str) -> dict: ...


class FinancialProvider(Protocol):
    def get_financial_reports(self, instruments: list[str], report_periods: list[str]) -> list[dict]: ...


class CapitalFlowProvider(Protocol):
    def get_capital_flow(self, instruments: list[str], start_date: str, end_date: str) -> list[dict]: ...


class NorthboundProvider(Protocol):
    def get_holdings(self, instruments: list[str], start_date: str, end_date: str) -> list[dict]: ...


class VerificationImportProvider(Protocol):
    def get_verification_records(self, selection_trade_date: str, verification_session_date: str) -> list[dict]: ...
