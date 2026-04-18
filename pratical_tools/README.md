# pratical_tools

Lightweight personal A-share helper focused on two tasks:

- premarket stock selection
- intraday watchlist monitoring

This package intentionally avoids provider registries, complex orchestration layers, and web dashboards. The main boundaries are:

- `market_data.py`: fetch, clean, normalize, cache
- `premarket_service.py`: filter, score, rank, write artifacts
- `intraday_service.py`: watchlist-only monitoring and alert stream
- `ui/`: PySide6 desktop views that read service/state only

## CLI

Run premarket selection with fixture data:

```powershell
python -m pratical_tools.main run-premarket --data-mode fixture --trade-date 2026-04-17
```

Run one intraday refresh with fixture data:

```powershell
python -m pratical_tools.main run-intraday --data-mode fixture --trade-date 2026-04-17
```

Run a Tushare smoke test:

```powershell
python -m pratical_tools.main smoke-premarket --data-mode real_tushare --trade-date 2026-04-17 --symbol-limit 20
```

Run an AKShare smoke test:

```powershell
python -m pratical_tools.main smoke-intraday --data-mode real_akshare --trade-date 2026-04-17 --symbols 000001.SZ,600519.SH --iterations 2 --interval-seconds 60
```

Default fixture tests:

```powershell
python -m unittest discover -s pratical_tools/tests -p "test_*.py"
```
