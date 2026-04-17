# QA Contract Round 2 Risk Grading

## Critical
- Provider timeout without recovery contract
  - Impact: daily run or backtest can abort before artifact publication.
  - Current mitigation: provider-mock tests prove fallback can work, but only when implemented inside the provider.
- Missing or stale announcements in an event-driven strategy
  - Impact: candidates can be emitted without a confirmed same-day event trigger.
  - Current mitigation: tested and documented as a behavior gap, not solved in production code.

## High
- Verification field missingness on capital / technical gates
  - Impact: false approval risk if schema drift is not detected; current scaffold correctly routes these to pending/manual review.
  - Current mitigation: integration coverage for empty verification imports and missing capital gate fields.
- Verification time skew
  - Impact: stale or mismatched T+1 verification rows can approve the wrong session.
  - Current mitigation: integration coverage confirms mismatched dates do not auto-approve.
- Suspension / halt inconsistency
  - Impact: non-tradable names could leak into candidate generation if upstream universe data drifts.
  - Current mitigation: integration coverage verifies suspended symbols are filtered out under the current universe contract.

## Medium
- Single-source fixture assumptions
  - Impact: cannot yet validate source divergence, conflicting timestamps, or fallback precedence using shipped fixtures alone.
  - Current mitigation: contract tests lock the canonical field surface and provider-mock tests exercise the fallback pattern.
- Data history insufficiency for MA windows
  - Impact: technical features can silently disappear when lookback bars are missing.
  - Current mitigation: fixture quality tests validate enough market history for the baseline scenario.

## Low
- CLI operator ergonomics
  - Impact: degraded runs may be harder to diagnose quickly from stdout alone.
  - Current mitigation: smoke tests verify command success and basic summary output.
