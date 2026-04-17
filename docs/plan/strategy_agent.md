# strategy_agent

- Primary filter is earnings-driven
- Capital and technical factors influence provisional scoring but only finalize after next-day gate verification
- Candidate state transitions are explicit and auditable
- Backtest uses `T-day event -> T+1 verification -> T+1 mock entry`
- All thresholds and weights are externalized in strategy YAML
