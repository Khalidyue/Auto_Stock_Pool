# architect_agent

- Python-first batch architecture under `src/auto_stock_pool/`
- Config-driven thresholds and source profiles under `configs/`
- Shared contracts in `domain/`
- Source-specific adapters in `data_ingest/`
- Replay and daily pipeline reuse the same strategy and gate logic
- Real trading remains disabled; only paper / mock adapters exist
