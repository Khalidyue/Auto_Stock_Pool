# Intraday Operator Queue

- Trade Date: 2026-04-17
- Run ID: intraday_20260417_20260418074912
- Status: SUCCEEDED
- Queue Size: 2
- Queue Hash: `4d23b3b095d99456`

| Symbol | Queue State | Provider | Signal | Alert Status | Missing Fields | Reasons | Action |
|---|---|---|---|---|---|---|---|
| SZSE.001309 | SUPPRESSED | healthy | WATCH | SUPPRESSED_BY_SYSTEM | - | ALERT_DEDUPE_SUPPRESSED; STATE_STABLE; TURNOVER_OK_ACTIVE; VOL_SURGE_ACTIVE; VWAP_HOLD_ACTIVE; WATCH_THRESHOLD_MET | Confirm suppressed alert and record acknowledge/suppress/escalate action. |
| SZSE.002463 | OPERATOR_TRACKED | healthy | DEFENSE | ESCALATED | - | DEFENSE_PULLBACK_TRIGGERED; DEFENSE_STATE_ACTIVE; MANUAL_DEFENSE_ESCALATION; PULLBACK_PRESSURE; SECOND_OPEN_FAIL_ACTIVE; TURNOVER_OK_ACTIVE; VOL_SURGE_ACTIVE | Re-evaluate intraday session after operator review. |
