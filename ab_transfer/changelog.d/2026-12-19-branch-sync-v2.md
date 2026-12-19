Current changes before commit:

- Send transfer dispatch, receive, reject, and cancel operations through Central's shared sync endpoint.
- Keep the exact queued event, and use existing routes for lookups, discrepancies, and other stock actions.

Files changed:

- ab_transfer/changelog.d/2026-12-19-branch-sync-v2.md
- ab_transfer/models/workflow.py
