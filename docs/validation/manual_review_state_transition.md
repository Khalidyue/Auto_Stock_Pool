# Manual Review State Transition

```mermaid
stateDiagram-v2
    [*] --> PENDING_SECONDARY
    [*] --> MANUAL_REVIEW_REQUIRED

    PENDING_SECONDARY --> RESOLVED: verification complete and pass
    PENDING_SECONDARY --> REJECTED: verification complete and fail
    PENDING_SECONDARY --> PENDING_SECONDARY: missing verification record/fields
    PENDING_SECONDARY --> MANUAL_REVIEW_REQUIRED: conflict or manual-review status

    MANUAL_REVIEW_REQUIRED --> RESOLVED: manual import fixed and re-verify pass
    MANUAL_REVIEW_REQUIRED --> REJECTED: manual import fixed and re-verify fail
    MANUAL_REVIEW_REQUIRED --> MANUAL_REVIEW_REQUIRED: unresolved conflict/missing fields

    RESOLVED --> [*]
    REJECTED --> [*]
```

## Transition Classification Used In Artifacts
- `resolved_approved`: unresolved symbol moved to `RESOLVED`
- `resolved_rejected`: unresolved symbol moved to `REJECTED`
- `still_pending`: unresolved symbol remains `PENDING_SECONDARY` or `MANUAL_REVIEW_REQUIRED`
- `newly_unresolved`: symbol newly appears in review queue
- `other`: non-standard transition for operator inspection
