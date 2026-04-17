# QA Contract Round 2 Must-Fix List

## P0
- Centralize provider retry / timeout / fallback orchestration instead of relying on provider-local recovery.
  - Current tests can prove fallback works only when the mock provider implements its own fallback logic.
  - A raw provider exception still bubbles out of the pipeline.
- Enforce announcement presence and event-time validity in the daily selection path.
  - Today the pipeline can still produce candidates when `announcements.json` is empty because it defaults to a report period fallback.
  - This is acceptable for scaffold stability but not for production-grade event-driven selection.

## P1
- Add explicit stale-data / freshness checks to provider outputs before strategy execution.
  - Current QA covers date alignment and missing verification rows, but there is no production freshness gate.
- Add first-class suspension and halt semantics to market / verification contracts.
  - Current coverage confirms suspended names are excluded from universe selection, but suspension status is not cross-checked against missing bars or verification input freshness.
- Add structured provider health telemetry.
  - Tests can observe success/failure only through results and raised exceptions, not through per-provider metrics or normalized error codes.

## P2
- Add negative-path CLI assertions for degraded runs.
  - Baseline command success is tested, but operator-facing stderr/stdout conventions for degraded or blocked runs are not frozen yet.
- Add cross-source divergence tests once real providers land.
  - Current fixture set is single-source and cannot yet validate conflict detection between primary and fallback providers.
