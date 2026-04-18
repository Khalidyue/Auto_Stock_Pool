# Intraday System Spec

## Scope
This document defines the first implementation boundary for the intraday system. The existing daily selection pipeline remains the premarket subsystem and is not replaced by this spec.

## Architectural Boundary
- Premarket subsystem responsibility:
  - produce the watchlist
  - expose static candidate score and rationale
  - expose pending/manual-review flags and risk tags
- Intraday subsystem responsibility:
  - consume `SessionSeed`
  - consume intraday `EventEnvelope`
  - maintain `MarketState`
  - drive `SignalState`
  - drive a unified `Decision Output Layer`
  - emit `ScoreSnapshot`, `AlertDecision`, `ActionRecommendation`, and `DecisionTrace`
  - persist `ReplayFrame` for deterministic replay

## Core Types
- `SessionSeed`
  - immutable input snapshot for a trade date
  - contains symbol list, static score, seed tier, candidate state, rationale, risk flags, and seed source refs
- `EventEnvelope`
  - canonicalized intraday event
  - contains `event_id`, `trade_date`, `symbol`, `event_time`, `ingest_time`, `event_type`, `source`, `source_refs`
- `MarketState`
  - per-symbol session state derived from the latest event history
  - contains latest price, session high/low, price change, pullback, liquidity/flow proxies, staleness, and event counters
- `SignalState`
  - one of `IDLE`, `WATCH`, `ARMED`, `TRIGGERED`, `DEFENSE`, `INVALIDATED`
- `SignalTransition`
  - transition record with from-state, to-state, reason codes, explanation, and evidence refs
- `ScoreSnapshot`
  - total score
  - `static_component_breakdown`
  - `dynamic_component_breakdown`
  - `penalty_breakdown`
  - `reason_codes`
  - `previous_total_score`
  - `score_delta`
  - `delta_explanation`
  - `threshold_snapshot`
- `AlertDecision`
  - outward-facing alert object
  - includes `alert_key`, `event_id`, `alert_type`, `alert_tier`, `signal_state`
  - includes `cooldown_decision`, `suppression_decision`, `escalation_decision`
  - carries score evidence, reason codes, and human-readable message
- `ActionRecommendation`
  - outward-facing paper-only / semi-auto suggestion
  - includes `recommendation_type`, `confidence`, `urgency`, `prerequisites`, `invalidation_conditions`
  - shares the same score evidence, reason codes, and source refs as the alert path
- `DecisionTrace`
  - records candidate alert/recommendation type
  - records cooldown, dedupe, suppression, escalation, and final output state
- `ReplayFrame`
  - event + market state + signal transition + score + alert + recommendation + decision trace at one event boundary

## State Machine Rules
- `IDLE -> WATCH`
  - score crosses `watch_score_min`
- `WATCH -> ARMED`
  - score crosses `armed_score_min`
- `ARMED -> TRIGGERED`
  - score crosses `trigger_score_min` and breakout confirmation is present
- `TRIGGERED -> DEFENSE`
  - pullback from session high exceeds `defense_pullback_pct`
- `ANY -> INVALIDATED`
  - score falls below `invalidate_score_below` or stale data invalidates trust
- `INVALIDATED -> WATCH`
  - allowed only on a new valid event that re-establishes score support

All thresholds are loaded from config, not hardcoded in strategy code.

## Alert Policy
- alert types:
  - `watch_alert`
  - `trigger_alert`
  - `defense_alert`
- alert tiers:
  - `watch`
  - `trigger`
  - `defense`
- all alerts:
  - respect per-type cooldown
  - are deduped when state and evidence are materially unchanged
  - may escalate only on state upgrade, risk worsening, or evidence strengthening
  - record suppression decisions even when not emitted
  - carry `reason_codes`, `source_refs`, score snapshot, and signal transition context

## Decision Output Layer
- input:
  - `SessionSeedRecord`
  - `MarketState`
  - `SignalTransition`
  - `ScoreSnapshot`
  - provider health context
  - operator lifecycle context
- output:
  - `AlertDecision`
  - `ActionRecommendation`
  - `DecisionTrace`
- rules:
  - alert and recommendation share one reason/evidence chain
  - recommendation cannot bypass alert/state/score logic
  - source degradation suppresses entry-oriented outputs before they reach operators
  - protective outputs may remain visible under degraded source health, but must carry degraded evidence

## Score Structure
- static score:
  - inherited from the premarket subsystem
  - broken down by `performance / capital / technical`
  - scaled by `intraday.scoring.static_weight` and `seed_tier_multipliers.*`
- dynamic score:
  - driven only by already-seen intraday state
  - phase-1 prioritized signals:
    - `VWAP_HOLD`
    - `LOCAL_BREAK_CONFIRM`
    - `VOL_SURGE`
    - `TURNOVER_OK`
    - `FIRST_OPEN_RESEAL`
- penalty score:
  - phase-1 prioritized penalties:
    - `SECOND_OPEN_FAIL`
    - `PULLBACK_PRESSURE`
    - `DEFENSE_STATE`
    - `INVALIDATED_STATE`
    - `STALE_INPUT`
- no future bars or post-close attribution may enter the live score path
- replay must persist the full score breakdown and delta explanation per frame

## First-Stage Event Source
- replay/local-file event source only
- minute-bar or snapshot granularity
- no L2 / tick-by-tick requirement in phase 1
- event source must be sorted by `event_time`, then `event_id`

## Recommendation Mapping
- `WATCH -> continue_watch`
- `ARMED -> near_trigger_prepare`
- `TRIGGERED -> trigger_confirm_attention`
- `DEFENSE -> defense_reduce_attention`
- `INVALIDATED -> invalidation_exit_review`
- all recommendations:
  - remain paper-only
  - never generate live orders
  - must carry disclaimer, confidence, urgency, prerequisites, and invalidation conditions

## Artifacts
- `runtime/candidates/session_seed_YYYYMMDD.json`
- `runtime/candidates/session_seed_YYYYMMDD.md`
- `runtime/replay/intraday/session_frames_YYYYMMDD.jsonl`
- `runtime/replay/intraday/session_alerts_YYYYMMDD.json`
- `runtime/replay/intraday/suppressed_alerts_YYYYMMDD.json`
- `runtime/replay/intraday/session_recommendations_YYYYMMDD.json`
- `runtime/replay/intraday/decision_summary_YYYYMMDD.json`
- `runtime/manifests/intraday_session_manifest_YYYYMMDD.json`
- `runtime/logs/intraday_session_YYYYMMDD.jsonl`
- `runtime/reviews/intraday/session_alerts_YYYYMMDD.md`
- `runtime/reviews/intraday/session_recommendations_YYYYMMDD.md`
- `runtime/reviews/intraday/suppressed_alerts_YYYYMMDD.md`
- `runtime/reviews/intraday/decision_summary_YYYYMMDD.md`

## Non-Goals
- no real auto trading
- no GUI workflow
- no tick-level fill simulator
- no replacement of the existing daily pipeline
