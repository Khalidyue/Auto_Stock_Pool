# Intraday Operator Workflow

## Goal
The intraday system now produces an operator-facing review loop on top of the existing alert / defense / replay backbone. The loop is designed for fail-closed, auditable human intervention without GUI automation or live order execution.

## Runtime Artifacts
- `runtime/reviews/intraday/session_alerts_YYYYMMDD.json`
- `runtime/reviews/intraday/session_alerts_YYYYMMDD.md`
- `runtime/reviews/intraday/session_recommendations_YYYYMMDD.json`
- `runtime/reviews/intraday/session_recommendations_YYYYMMDD.md`
- `runtime/reviews/intraday/suppressed_alerts_YYYYMMDD.json`
- `runtime/reviews/intraday/suppressed_alerts_YYYYMMDD.md`
- `runtime/reviews/intraday/decision_summary_YYYYMMDD.json`
- `runtime/reviews/intraday/decision_summary_YYYYMMDD.md`
- `runtime/reviews/intraday/operator_queue_YYYYMMDD.json`
- `runtime/reviews/intraday/operator_queue_YYYYMMDD.md`
- `runtime/reviews/intraday/alert_status_YYYYMMDD.json`
- `runtime/reviews/intraday/alert_status_YYYYMMDD.md`
- `runtime/reviews/intraday/manual_input_summary_YYYYMMDD.json`
- `runtime/reviews/intraday/manual_input_summary_YYYYMMDD.md`
- `runtime/reviews/intraday/manual_replay_diff_YYYYMMDD.json`
- `runtime/reviews/intraday/manual_replay_diff_YYYYMMDD.md`
- `runtime/reviews/intraday/operator_actions_YYYYMMDD.jsonl`
- `runtime/manual/intraday_events_YYYYMMDD.jsonl`
- `runtime/manual/intraday_overrides_YYYYMMDD.jsonl`

## Operator Loop
1. Run `run-intraday-session` or `replay-session`.
2. Read `decision_summary_YYYYMMDD.md` to see how many candidate alerts were reduced by cooldown, dedupe, source issue, or operator lifecycle.
3. Read `session_alerts_YYYYMMDD.md` and `session_recommendations_YYYYMMDD.md` for outward-facing emitted outputs.
4. Read `suppressed_alerts_YYYYMMDD.md` to understand why an output candidate was withheld.
5. Read `operator_queue_YYYYMMDD.md` to see which symbols are `SUPPRESSED`, `DOWNGRADED`, `PENDING_INPUT`, or `MANUAL_REVIEW_REQUIRED`.
6. Read `alert_status_YYYYMMDD.md` to see which alert is still `OPEN`, which was system-suppressed, and which operator lifecycle action has already been recorded.
4. If data is missing or wrong:
   - append canonical manual rows to `runtime/manual/intraday_events_YYYYMMDD.jsonl`
   - or append field-patch rows to `runtime/manual/intraday_overrides_YYYYMMDD.jsonl`
7. If an alert needs explicit desk handling, record an action with `record-intraday-action`.
8. Run `re-evaluate-intraday` to rebuild the session from the canonical event log plus manual imports / overrides and refresh all operator artifacts.
9. Read `manual_replay_diff_YYYYMMDD.md` to see pre/post intervention differences.

## Manual Event Import Schema
Manual event import uses canonical intraday event rows. Recommended fields:

```json
{
  "event_id": "manual-002463-0936",
  "trade_date": "2026-04-17",
  "symbol": "SZSE.002463",
  "event_time": "2026-04-17T09:36:00+08:00",
  "ingest_time": "2026-04-17T09:36:10+08:00",
  "event_type": "minute_bar",
  "last_price": 37.2,
  "reference_price": 34.8,
  "volume_ratio": 3.8,
  "turnover_pct": 2.1,
  "flow_strength": 0.92,
  "breakout_confirmed": true,
  "source": "manual_intraday_import",
  "source_refs": ["operator:desk", "manual_event_import:test"],
  "reason_codes": ["MANUAL_EVENT_IMPORT"],
  "operator_id": "desk-1",
  "action_ts": "2026-04-17T09:36:20+08:00"
}
```

## Manual Override Schema
Manual override patches an existing canonical event identified by `symbol + event_time + event_type`.

```json
{
  "override_id": "override-002463-0935",
  "trade_date": "2026-04-17",
  "symbol": "SZSE.002463",
  "event_time": "2026-04-17T09:35:00+08:00",
  "event_type": "minute_bar",
  "field_patch": {
    "breakout_confirmed": true,
    "flow_strength": 0.9
  },
  "reason_codes": ["MANUAL_OVERRIDE_CONFIRMED"],
  "source_refs": ["operator:call-back"],
  "action_ts": "2026-04-17T09:40:00+08:00"
}
```

## Operator Action Schema
Every operator action is recorded as JSONL and must carry timestamp, reason code, and source ref.

Supported `action_type`:
- `acknowledge_alert`
- `suppress_alert`
- `close_alert`
- `escalate_alert`
- `reopen_alert`

Recorded fields:
- `action_id`
- `trade_date`
- `action_ts`
- `operator_id`
- `action_type`
- `symbol`
- `event_time`
- `alert_tier`
- `target_key`
- `reason_codes`
- `source_refs`
- `note`

## Commands
- Build or refresh baseline session:
  - `python run.py run-intraday-session --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source replay`
- Record an operator alert action:
  - `python run.py record-intraday-action --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --operator-id desk-1 --action-type acknowledge_alert --symbol SZSE.002463 --event-time 2026-04-17T09:35:00+08:00 --alert-tier trigger --reason-code OPERATOR_CONFIRMED_BREAKOUT --source-ref operator_note:desk-1`
- Re-run intraday decisions after manual inputs:
  - `python run.py re-evaluate-intraday --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20`

## Audit Guarantees
- every emitted alert, suppressed alert, and recommendation shares one evidence chain:
  - score snapshot
  - signal transition
  - reason codes
  - source refs
  - provider context
  - operator context
- Manual event imports are preserved in `manual_replay_input_YYYYMMDD.jsonl` during re-evaluation.
- Overrides are expanded into `manual_input_summary_YYYYMMDD.json` with `override_audit`.
- Operator alert actions stay in append-only JSONL form.
- `manual_replay_diff_YYYYMMDD.json` captures before/after fingerprints, state changes, and alert set changes.
