# QA Contract Round 3 Risk Grading

## Critical
- None currently open in shipped fixture and mocked-provider paths.

## High
- Verification field missingness on capital / technical gates
  - Impact: false approval risk if schema drift is not detected.
  - Current mitigation: pending/manual review routing plus re-verify artifacts and tests.
- Verification time skew
  - Impact: stale or mismatched T+1 verification rows can approve the wrong session.
  - Current mitigation: integration coverage confirms mismatched dates do not auto-approve.
- Suspension / halt inconsistency
  - Impact: non-tradable names could leak into candidate generation if upstream universe data drifts.
  - Current mitigation: integration coverage verifies suspended symbols are filtered out under the current universe contract.
- Real-provider drift beyond mocked conflict cases
  - Impact: newly enabled HTTP providers may change schema or freshness behavior.
  - Current mitigation: centralized adjudication, conflict detection, and disabled-by-default real providers.

## Medium
- Cross-source divergence breadth
  - Impact: not every provider pair has a fixture-backed divergence suite yet.
  - Current mitigation: announcement conflict and timeout/fallback adjudication tests cover the critical paths.
- Data history insufficiency for MA windows
  - Impact: technical features can silently disappear when lookback bars are missing.
  - Current mitigation: fixture quality tests validate enough market history for the baseline scenario.

## Low
- CLI verbosity
  - Impact: stdout remains compact while the detailed explanation lives in artifacts.
  - Current mitigation: review queue, provider health manifest, run summary, and error traces are all written deterministically.
