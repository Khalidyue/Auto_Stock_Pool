# Decision Output Layer Design Note

## Goal
Unify intraday outward-facing outputs so alerting and semi-automatic playbook suggestions are generated from the same state, score, provider-health, and operator-lifecycle context.

## Inputs
- `SessionSeedRecord`
- `EventEnvelope`
- `MarketState`
- `SignalTransition`
- `ScoreSnapshot`
- per-symbol provider health context
- provider health overview
- operator action context

## Outputs
- `AlertDecision`
- `ActionRecommendation`
- `DecisionTrace`

## Core Decisions
- The orchestrator no longer asks separate alert and defense components to judge the same event.
- A single decision engine evaluates candidate output, cooldown, dedupe, source degradation, operator suppression, escalation, and publication state.
- `AlertDecision` and `ActionRecommendation` reuse the same evidence object, so replay can explain both emitted and suppressed outputs from one trace.

## Alert Policy
- Supported alert types:
  - `watch_alert`
  - `trigger_alert`
  - `defense_alert`
- Supported alert tiers:
  - `watch`
  - `trigger`
  - `defense`
- Policy order:
  1. candidate output from state + score
  2. cooldown
  3. dedupe
  4. source / operator suppression
  5. escalation eligibility
  6. final message and outward publication

## Recommendation Policy
- Supported recommendation types:
  - `continue_watch`
  - `near_trigger_prepare`
  - `trigger_confirm_attention`
  - `defense_reduce_attention`
  - `invalidation_exit_review`
- Recommendations never bypass the alert path.
- Entry-oriented recommendations are suppressed when source health degrades.
- Protective recommendations may still publish under degraded source health, but they must carry degraded evidence.
- All recommendations carry the fixed disclaimer: `paper-only / semi-auto suggestion only`.

## Artifacts
- Replay JSON artifacts:
  - `session_alerts_YYYYMMDD.json`
  - `suppressed_alerts_YYYYMMDD.json`
  - `session_recommendations_YYYYMMDD.json`
  - `decision_summary_YYYYMMDD.json`
- Operator-facing Markdown mirrors:
  - `session_alerts_YYYYMMDD.md`
  - `suppressed_alerts_YYYYMMDD.md`
  - `session_recommendations_YYYYMMDD.md`
  - `decision_summary_YYYYMMDD.md`

## Noise Control Metrics
- `candidate_alert_count_before_policy`
- `emitted_alert_count_after_policy`
- `suppressed_alert_count`
- `cooldown_suppressed_count`
- `dedupe_suppressed_count`
- `source_issue_suppressed_count`
- `operator_suppressed_count`
- `noise_reduction_ratio`
