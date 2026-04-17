"""Data ingest adapters."""
from auto_stock_pool.data_ingest.local_file import (
    LocalAnnouncementProvider,
    LocalCapitalFlowProvider,
    LocalFinancialProvider,
    LocalMarketDataProvider,
    LocalNorthboundProvider,
    LocalTradingCalendarProvider,
    LocalUniverseProvider,
    LocalVerificationImportProvider,
)

__all__ = [
    "LocalAnnouncementProvider",
    "LocalCapitalFlowProvider",
    "LocalFinancialProvider",
    "LocalMarketDataProvider",
    "LocalNorthboundProvider",
    "LocalTradingCalendarProvider",
    "LocalUniverseProvider",
    "LocalVerificationImportProvider",
]
