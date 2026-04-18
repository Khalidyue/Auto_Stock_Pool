# Re-Verify Command Note

## Command
```bash
python run.py re-verify --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

## What It Does
- Re-runs the daily pipeline for the same trade date/session date after manual data updates.
- Rebuilds the manual review queue.
- Writes transition artifacts:
  - `runtime/reviews/manual_review_transition_20260417_20260420.json`
  - `runtime/reviews/manual_review_transition_20260417_20260420.md`
- Prints status summary including:
  - approved
  - pending
  - manual_review
  - resolved_approved
  - still_pending

## Operator Expectation
- If manual import is complete and valid, unresolved symbols should transition to `RESOLVED` (approved path) or `REJECTED`.
- If required fields remain missing/conflicting, symbols remain in pending/manual review and appear in transition counts as `still_pending`.
