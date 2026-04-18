# Decision Output Artifact Examples

## Example Alert Message

```text
SZSE.002463 trigger confirmed: state=TRIGGERED score=87.58 evidence=BREAKOUT_CONFIRMED, LOCAL_BREAK_CONFIRM_ACTIVE, VOL_SURGE_ACTIVE
```

## Example Suppressed Alert

```json
{
  "alert_type": "watch_alert",
  "alert_tier": "watch",
  "symbol": "SZSE.001309",
  "event_time": "2026-04-17T09:46:00+08:00",
  "reason_codes": [
    "ALERT_DEDUPE_SUPPRESSED",
    "STATE_STABLE",
    "TURNOVER_OK_ACTIVE",
    "VOL_SURGE_ACTIVE",
    "VWAP_HOLD_ACTIVE",
    "WATCH_THRESHOLD_MET"
  ],
  "suppression_decision": {
    "suppressed": true,
    "category": "dedupe",
    "reason_codes": ["ALERT_DEDUPE_SUPPRESSED"]
  }
}
```

## Example Recommendation Card

```json
{
  "recommendation_type": "trigger_confirm_attention",
  "symbol": "SZSE.002463",
  "event_time": "2026-04-17T09:35:00+08:00",
  "signal_state": "TRIGGERED",
  "confidence": 0.8758,
  "urgency": "high",
  "prerequisites": [
    "state=TRIGGERED",
    "breakout_confirmed",
    "score>=80.00"
  ],
  "invalidation_conditions": [
    "state=DEFENSE",
    "state=INVALIDATED",
    "breakout failure on new event"
  ],
  "operator_explanation": "Trigger confirmed. Treat as paper-only attention item and verify continuation quality.",
  "disclaimer": "paper-only / semi-auto suggestion only"
}
```

## Example Decision Summary

```json
{
  "candidate_alert_count_before_policy": 6,
  "emitted_alert_count_after_policy": 4,
  "suppressed_alert_count": 2,
  "cooldown_suppressed_count": 1,
  "dedupe_suppressed_count": 1,
  "source_issue_suppressed_count": 0,
  "operator_suppressed_count": 0,
  "noise_reduction_ratio": 0.3333
}
```
