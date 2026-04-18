# Provider Health Adjudication

## State Machine
- `healthy`: primary source returned trusted canonical rows.
- `degraded`: fallback source was used, or a trusted source returned with non-fail-closed warnings.
- `unavailable`: no usable rows were available after retries and fallback attempts.
- `conflicting`: primary and secondary rows disagree on canonical keys or values.
- `stale`: rows exist but do not match the expected trade date / effective date.

## Fallback Orchestration Note
- `ProviderChain.read_result()` is the single adjudication point.
- It records every attempt, applies staleness and conflict checks, and decides whether the result is usable, degraded, manual-review-only, or fail-closed.
- Strategy code never sees provider-native fields; it only receives canonical rows or an empty result.

## Provider Health Summary Example
```json
{
  "announcements": {
    "state": "conflicting",
    "fail_closed": true,
    "reason_codes": ["ANNOUNCEMENTS_SOURCE_CONFLICT"]
  },
  "capital_flow": {
    "state": "degraded",
    "fallback_used": true,
    "reason_codes": []
  }
}
```

## Policy Table
| Capability | Empty | Conflict | Stale | Fallback | Default Outcome |
|---|---|---|---|---|---|
| announcements | fail-closed | fail-closed | fail-closed | yes | block run or manual review |
| market_bars | degrade if fallback exists | compare + warn | fail-closed on stale bars | yes | pending / manual review, never silent trust |
| capital_flow | degrade if fallback exists | compare + warn | warn | yes | provisional scoring may continue, approval still depends on verification |
| northbound | degrade if fallback exists | compare + warn | warn | yes | manual review or pending when verification confidence is insufficient |
| verification_import | pending/manual review | n/a | warn on stale session | manual operator update | no auto approval without usable verification |
