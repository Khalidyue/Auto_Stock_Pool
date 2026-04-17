# Auto_Stock_Pool

Config-driven A-share stock selection scaffold focused on:

- automatic candidate discovery
- historical replay / backtest
- daily candidate publication
- paper-trading / dry-run preview only

## Current Scope

This repository implements a V1 batch pipeline around the strategy described in [strategy_spec.md](strategy_spec.md) and [deep-research-report.md](deep-research-report.md).

Key constraints:

- `业绩驱动` is the primary automated hard filter.
- `资金行为` and `技术结构` are mandatory `次日二次核验闸门`.
- Missing or conflicting verification data is fail-closed.
- Real trading is disabled by default and only mock/paper interfaces are implemented.
- All thresholds are externalized in YAML config.

## Layout

- `configs/`: system, strategy, sources, backtest, execution, and environment profiles
- `docs/plan/`: architecture / data / strategy / QA planning docs
- `src/auto_stock_pool/`: implementation
- `tests/`: unit / contract / integration / replay tests
- `runtime/`: generated outputs and artifacts

## Quick Start

Run the daily sample pipeline:

```powershell
python run.py run-daily --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

Run the sample replay / backtest:

```powershell
python run.py run-backtest --start-date 2026-04-17 --end-date 2026-04-17
```

Run the test suite:

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

## Data Source Mode

V1 ships with local-file adapters and sample fixtures so the full flow can run offline. The source abstraction is already split into:

- `primary`
- `secondary`
- `manual_import`

This lets future implementation swap in stable terminal exports, commercial APIs, or official feeds without changing strategy code.
