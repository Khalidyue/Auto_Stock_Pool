# Runbook

## Default Fixture Workflow

Premarket:

```powershell
python -m pratical_tools.main run-premarket --data-mode fixture --trade-date 2026-04-17
```

Intraday:

```powershell
python -m pratical_tools.main run-intraday --data-mode fixture --trade-date 2026-04-17
```

## Real Data Smoke Tests

These commands are not part of the default fixture test suite.

### Tushare premarket smoke

Required environment variable:

- `TUSHARE_TOKEN`

Command:

```powershell
python -m pratical_tools.main smoke-premarket --data-mode real_tushare --trade-date 2026-04-17 --symbol-limit 20
```

Validation goals:

- daily and daily_basic can be fetched and normalized
- financial/performance fields can be fetched and normalized
- premarket scoring and artifact generation run end to end

Failure policy:

- missing token fails immediately
- permission errors must be explicit
- empty financial data must not be treated as success

### AKShare intraday smoke

AKShare does not require a token in the current implementation.

Command:

```powershell
python -m pratical_tools.main smoke-intraday --data-mode real_akshare --trade-date 2026-04-17 --symbols 000001.SZ,600519.SH --iterations 2 --interval-seconds 60
```

Validation goals:

- minute bars can be fetched for a small watchlist
- snapshots, VWAP, breakout flags, and alert events can be generated
- board-state output remains approximate

### Hybrid smoke

```powershell
python -m pratical_tools.main smoke-hybrid --data-mode hybrid --trade-date 2026-04-17 --symbol-limit 10 --iterations 2 --interval-seconds 60
```

## Optional Proxy Environment Variables

- `HTTP_PROXY`
- `HTTPS_PROXY`

## Desktop UI

The desktop UI depends on `PySide6` and `pyqtgraph`.

```powershell
python -m pratical_tools.main ui --data-mode fixture --trade-date 2026-04-17
```
