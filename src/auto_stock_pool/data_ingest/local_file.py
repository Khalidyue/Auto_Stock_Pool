from __future__ import annotations

from typing import Any

from ..config.schema import AppConfig
from ..providers.factory import ProviderChain
from ..providers.health import ProviderHealthState, ProviderReadResult


class LocalSourceReader:
    def __init__(self, config: AppConfig, capability: str) -> None:
        self.config = config
        self.capability = capability
        self.chain = ProviderChain(config, capability)
        self.last_read_result = ProviderReadResult(
            capability=capability,
            state=ProviderHealthState.UNAVAILABLE,
        )

    def read(self, query: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self.last_read_result = self.chain.read_result(query or {})
        return self.last_read_result.rows

    def _primary_kind(self) -> str:
        return self.config.sources[self.capability].primary.kind

    def health_snapshot(self) -> dict[str, Any]:
        return self.last_read_result.to_dict()


class LocalTradingCalendarProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "calendar")

    def get_calendar(self, start_date: str, end_date: str, exchange: str = "A_SHARE") -> list[dict]:
        return [
            row
            for row in self.read({"start_date": start_date, "end_date": end_date, "exchange": exchange})
            if start_date <= row["trade_date"] <= end_date and row.get("exchange", exchange) == exchange
        ]


class LocalUniverseProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "universe")

    def get_universe(self, as_of_date: str) -> list[dict]:
        return self.read({"as_of_date": as_of_date})


class LocalAnnouncementProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "announcements")

    def list_announcements(self, start_ts: str, end_ts: str, types: list[str] | None = None) -> list[dict]:
        rows = [
            row
            for row in self.read({"start_ts": start_ts, "end_ts": end_ts})
            if start_ts <= row["publish_ts"] <= end_ts
        ]
        if types:
            rows = [row for row in rows if row["announcement_type"] in types]
        return rows

    def get_announcement_detail(self, announcement_id: str) -> dict:
        for row in self.read({"announcement_id": announcement_id}):
            if row.get("announcement_id") == announcement_id:
                return row
        return {}


class LocalFinancialProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "fundamentals")

    def get_financial_reports(self, instruments: list[str], report_periods: list[str]) -> list[dict]:
        return [
            row
            for row in self.read({"instruments": instruments, "report_periods": report_periods})
            if row["symbol"] in instruments and row.get("report_period", "") in report_periods
        ]


class LocalMarketDataProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "market_bars")

    def get_eod_bars(
        self, instruments: list[str], start_date: str, end_date: str, adjust_mode: str = "none"
    ) -> list[dict]:
        if self._primary_kind() == "provider_ref":
            rows: list[dict] = []
            for instrument in instruments:
                rows.extend(
                    self.read(
                        {
                            "instrument": instrument,
                            "start_date": start_date,
                            "end_date": end_date,
                            "adjust_mode": adjust_mode,
                        }
                    )
                )
            return [
                row
                for row in rows
                if row["symbol"] in instruments and start_date <= row["trade_date"] <= end_date
            ]
        return [
            row
            for row in self.read(
                {
                    "instruments": instruments,
                    "start_date": start_date,
                    "end_date": end_date,
                    "adjust_mode": adjust_mode,
                }
            )
            if row["symbol"] in instruments and start_date <= row["trade_date"] <= end_date
        ]


class LocalCapitalFlowProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "capital_flow")

    def get_capital_flow(self, instruments: list[str], start_date: str, end_date: str) -> list[dict]:
        if self._primary_kind() == "provider_ref":
            rows: list[dict] = []
            for instrument in instruments:
                rows.extend(
                    self.read({"instrument": instrument, "start_date": start_date, "end_date": end_date})
                )
            return [
                row
                for row in rows
                if row["symbol"] in instruments and start_date <= row["trade_date"] <= end_date
            ]
        return [
            row
            for row in self.read({"instruments": instruments, "start_date": start_date, "end_date": end_date})
            if row["symbol"] in instruments and start_date <= row["trade_date"] <= end_date
        ]


class LocalNorthboundProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "northbound")

    def get_holdings(self, instruments: list[str], start_date: str, end_date: str) -> list[dict]:
        if self._primary_kind() == "provider_ref":
            rows: list[dict] = []
            for instrument in instruments:
                rows.extend(
                    self.read({"instrument": instrument, "start_date": start_date, "end_date": end_date})
                )
            return [
                row
                for row in rows
                if row["symbol"] in instruments and start_date <= row["trade_date"] <= end_date
            ]
        return [
            row
            for row in self.read({"instruments": instruments, "start_date": start_date, "end_date": end_date})
            if row["symbol"] in instruments and start_date <= row["trade_date"] <= end_date
        ]


class LocalVerificationImportProvider(LocalSourceReader):
    def __init__(self, config: AppConfig) -> None:
        super().__init__(config, "verification_import")

    def get_verification_records(self, selection_trade_date: str, verification_session_date: str) -> list[dict]:
        return [
            row
            for row in self.read(
                {
                    "selection_trade_date": selection_trade_date,
                    "verification_session_date": verification_session_date,
                }
            )
            if row["selection_trade_date"] == selection_trade_date
            and row["verification_session_date"] == verification_session_date
        ]
