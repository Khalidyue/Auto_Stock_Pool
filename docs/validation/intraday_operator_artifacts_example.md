# Intraday Operator Artifact Example

## Queue Example

Excerpt from `operator_queue_20260417.json`:

```json
{
  "symbol": "SZSE.001309",
  "queue_state": "SUPPRESSED",
  "provider_state": "healthy",
  "latest_signal_state": "WATCH",
  "latest_alert_status": "SUPPRESSED_BY_SYSTEM",
  "reason_codes": ["STATE_STABLE", "WATCH_THRESHOLD_MET"],
  "missing_fields": [],
  "required_action": "Confirm suppressed alert and record acknowledge/suppress/escalate action."
}
```

Interpretation:
- the symbol is still being tracked
- the latest watch-tier alert was not emitted
- the operator needs to either accept the suppression or explicitly escalate/acknowledge it

## Alert Lifecycle Example

Excerpt from `alert_status_20260417.json` after an operator acknowledgment:

```json
{
  "alert_key": "SZSE.002463|2026-04-17T09:35:00+08:00|trigger",
  "symbol": "SZSE.002463",
  "event_time": "2026-04-17T09:35:00+08:00",
  "alert_tier": "trigger",
  "system_status": "EMITTED",
  "operator_status": "ACKNOWLEDGED",
  "operator_action_type": "acknowledge_alert",
  "operator_reason_codes": ["OPERATOR_CONFIRMED_BREAKOUT"],
  "operator_source_refs": ["operator_note:desk-1"]
}
```

Interpretation:
- the system emitted the trigger alert
- the operator explicitly acknowledged it
- the action is traceable to a reason code and source ref

## Manual Input Summary Example

Excerpt from `manual_input_summary_20260417.json`:

```json
{
  "summary": {
    "manual_event_count": 1,
    "manual_override_count": 0,
    "applied_override_count": 0,
    "unresolved_override_count": 0,
    "operator_action_count": 1,
    "merged_input_hash": "..."
  }
}
```

Interpretation:
- one manual minute event was added
- no unresolved override remains
- re-evaluation used a concrete merged input snapshot

## Manual Replay Diff Example

Excerpt from `manual_replay_diff_20260417.json`:

```json
{
  "baseline_fingerprint": "base1234abcd5678",
  "current_fingerprint": "newf5678abcd1234",
  "manual_event_count": 1,
  "state_changes": [
    {"symbol": "SZSE.002463", "before": "WATCH", "after": "TRIGGERED"}
  ],
  "new_alerts": [
    "SZSE.002463|2026-04-17T09:36:00+08:00|trigger"
  ]
}
```

Interpretation:
- replay was deterministic both before and after manual intervention
- the only change came from audited operator input
- the diff can be inspected without reading raw code or guessing state transitions
