# Intraday Minute Provider Design

## Goal
Introduce one controlled real intraday minute-bar provider without changing the existing event-driven session core. Replay/local-file remains the safest default path; real minute-bar access is enabled only in canary profiles.

## Capability
- capability: `intraday_events`
- primary real provider: `eastmoney_intraday_minute_http`
- fallback provider: replay/local-file or manual import

## Canonical Mapping
All provider rows must first map into canonical intraday event rows, then into `EventEnvelope`.

Canonical row contract:
- `symbol`
- `trade_date`
- `event_time`
- `ingest_time`
- `event_type`
- `last_price`
- `reference_price`
- `volume_ratio`
- `turnover_pct`
- `flow_strength`
- `breakout_confirmed`
- `is_suspended`
- `source`
- `source_refs`

Mapping rules:
- `event_type = minute_bar`
- `last_price <- close`
- `event_time <- minute timestamp`
- `ingest_time <- provider fetch time if source does not provide one`
- `reference_price <- provider field if present, otherwise fallback to seed/event default`
- `volume_ratio / turnover_pct / flow_strength` default to conservative zero-like values and append reason codes
- `breakout_confirmed` is derived in the canonicalization layer, not trusted as a raw provider field

## Runtime Policy
Replay and real mode share the same session orchestrator. Only the source reader and event policy differ.

Real-mode behavior:
- read watchlist symbols only
- fetch minute rows per symbol
- aggregate provider health across symbols
- convert rows to canonical events
- run boundary policy before state-machine evaluation
- persist canonical event log for later replay

## Health And Fallback
Provider outcomes:
- timeout / empty / unavailable:
  - use replay fallback when enabled
  - mark session `degraded`
  - suppress alerts for affected symbols
- source conflict:
  - mark affected symbols as `manual_review_required`
  - do not emit alerts for those symbols
- stale / out-of-order / session-boundary violations:
  - keep audit trail
  - suppress or reject event before it reaches the state machine

## Artifact Expectations
- intraday provider health summary
- canonical intraday event log
- event audit with accepted/rejected/suppressed reasons
- session frames / alerts / recommendations
- replay should default to canonical event logs emitted by the most recent real run
