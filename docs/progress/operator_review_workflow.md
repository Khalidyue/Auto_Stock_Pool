# Operator Manual Review Workflow

## Goal
Close the loop for `PENDING_SECONDARY` and `MANUAL_REVIEW_REQUIRED` candidates using queue artifacts, manual import updates, and re-verification.

## Daily Steps
1. Run daily selection:
```bash
python run.py run-daily --trade-date YYYY-MM-DD --verification-session-date YYYY-MM-DD
```
2. Open queue artifacts:
- `runtime/reviews/manual_review_queue_YYYYMMDD.json`
- `runtime/reviews/manual_review_queue_YYYYMMDD.md`
3. For each unresolved symbol, inspect:
- `candidate_state`
- `reason_codes`
- `missing_fields`
- `required_action`
4. Update manual data source (`verification_import`) with missing or corrected fields.
5. Trigger re-verification:
```bash
python run.py re-verify --trade-date YYYY-MM-DD --verification-session-date YYYY-MM-DD
```
6. Check transition artifacts:
- `runtime/reviews/manual_review_transition_YYYYMMDD_YYYYMMDD.json`
- `runtime/reviews/manual_review_transition_YYYYMMDD_YYYYMMDD.md`
7. Confirm transitions are explainable:
- `resolved_approved`
- `resolved_rejected`
- `still_pending`
- `newly_unresolved`

## Fail-Closed Principle
- External source issues do not silently pass candidates.
- Missing or conflicting verification data remains pending or manual review until operator action resolves it.
