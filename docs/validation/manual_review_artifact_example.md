# Manual Review Artifact Example

## Queue JSON Example
```json
{
  "trade_date": "2026-04-17",
  "verification_session_date": "2026-04-20",
  "run_id": "20260417_20260417041050",
  "status": "DEGRADED",
  "summary": {
    "manual_review": 1,
    "pending_secondary": 1,
    "blocked_by_announcement": 0,
    "unresolved_total": 2,
    "queue_hash": "f4e9a922e9705e12",
    "idempotent_replay": false,
    "transition_counts": {
      "resolved_approved": 0,
      "resolved_rejected": 0,
      "still_pending": 1,
      "newly_unresolved": 1,
      "other": 0
    }
  },
  "items": [
    {
      "symbol": "SZSE.002463",
      "candidate_state": "MANUAL_REVIEW_REQUIRED",
      "reason_codes": ["MISSING_VOLUME_RATIO_VALUE"],
      "missing_fields": ["volume_ratio_value"],
      "required_action": "Resolve missing or conflicting fields and run re-verify."
    }
  ]
}
```

## Transition JSON Example
```json
{
  "trade_date": "2026-04-17",
  "verification_session_date": "2026-04-20",
  "idempotent_replay": false,
  "counts": {
    "resolved_approved": 1,
    "resolved_rejected": 0,
    "still_pending": 1,
    "newly_unresolved": 0,
    "other": 0
  },
  "transitions": [
    {
      "symbol": "SZSE.002463",
      "from_state": "MANUAL_REVIEW_REQUIRED",
      "to_state": "RESOLVED",
      "transition_type": "resolved_approved"
    }
  ]
}
```
