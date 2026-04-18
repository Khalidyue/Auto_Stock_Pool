# QA Contract Round 3 Must-Fix List

## P0
- None from rounds 2-3 remain open.

## P1
- Freeze operator-facing degraded / blocked CLI text.
  - The commands now emit artifacts and summaries, but stdout wording is still minimal.
- Expand freshness checks beyond date alignment.
  - Current stale handling is centered on expected trade/effective dates, not source publish lag SLAs.

## P2
- Add broader real-provider smoke canaries before production enablement.
  - Current conflict/fallback coverage is strong in fixture and mocked flows, but real HTTP endpoints remain disabled by default.
