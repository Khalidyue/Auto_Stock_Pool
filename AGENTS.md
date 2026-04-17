# AGENTS

## Collaboration Contract

- Keep strategy logic config-driven.
- Do not hardcode thresholds in code.
- Preserve the boundary: `performance -> provisional candidate -> secondary verification -> final candidate -> paper preview`.
- Treat real brokerage integration as disabled-by-default. Only interfaces and mock executors are allowed.
- Prefer source-agnostic provider ports over vendor-specific logic in strategy code.

## Delivery Rules

- All candidate decisions must be auditable.
- All outputs must include config version or config hash.
- Missing or conflicting capital / technical verification data must never auto-pass.
- Replay and backtest must share the same state machine and gate logic as the daily pipeline.

## Review Priorities

- State-machine correctness
- Look-ahead avoidance
- Idempotent pipeline stages
- Clear artifact contracts
- Fallback and degraded-mode behavior
