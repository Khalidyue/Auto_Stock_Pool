# Architecture

`pratical_tools` is a personal-use desktop helper, not an execution platform.

Core modules:

- `market_data.py`: all external data access and normalization
- `premarket_service.py`: premarket filters, scoring, ranking, artifacts
- `intraday_service.py`: watchlist-only minute monitoring and alert stream
- `ui/`: PySide6 views and state containers

Explicit non-goals:

- no provider registry
- no event bus
- no automatic trading
- no broker integration
- no full-market intraday scan

Data modes:

- `fixture`
- `real_tushare`
- `real_akshare`
- `hybrid`
