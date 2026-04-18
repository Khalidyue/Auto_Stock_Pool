# Announcement Hard Gating

## Design Note
- Announcement gating now runs before provisional candidates can enter the secondary verification path.
- The gate trusts only announcement rows whose `publish_ts`, `report_period`, `effective_trade_date`, and `announcement_type` can be mapped into strategy-level performance semantics.
- When the announcement source is empty or every row is untrusted, the run becomes `BLOCKED`; no symbol can reach automatic approval.

## Trigger Rule Table
| Trigger | Reason Code | Outcome |
|---|---|---|
| announcements provider returns empty | `ANNOUNCEMENTS_PROVIDER_EMPTY` | block all symbols |
| `publish_ts` invalid or missing | `ANNOUNCEMENT_PUBLISH_TS_UNRELIABLE` | manual review / hard block |
| `report_period` invalid or missing | `ANNOUNCEMENT_REPORT_PERIOD_UNRELIABLE` | manual review / hard block |
| `effective_trade_date` invalid, stale, or earlier than publish time | `ANNOUNCEMENT_EFFECTIVE_TRADE_DATE_UNRELIABLE`, `ANNOUNCEMENT_EFFECTIVE_DATE_STALE`, `ANNOUNCEMENT_EFFECTIVE_DATE_BEFORE_PUBLISH_TS` | manual review / hard block |
| `announcement_type` unmappable | `ANNOUNCEMENT_TYPE_UNMAPPABLE` | manual review / hard block |
| same `symbol + report_period` has conflicting effective dates | `ANNOUNCEMENT_CONFLICTING_EFFECTIVE_TRADE_DATE` | manual review / hard block |

## State Flow Before / After
- Before:
  - empty announcements could still fall back to a default report period
  - fundamentals could still load
  - provisional and approved candidates were still possible
- After:
  - announcement gate runs first
  - blocked symbols are routed to manual review artifacts
  - `block_all=true` forces the run status to `BLOCKED`
  - no announcement-blocked symbol can enter automatic approval

## Must-Fix Conclusion
- Round 2 must-fix item "missing announcements can still produce candidates" is closed.
- Residual risk is no longer silent pass; the remaining operator burden is manual import quality and conflict resolution.
