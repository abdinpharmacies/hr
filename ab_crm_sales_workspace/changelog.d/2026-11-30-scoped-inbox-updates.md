Current changes before commit:

- Add an optional bounded conversation filter to the existing inbox read, retaining its employee-session, company, branch, account and record-rule scopes.
- Reconcile known first-page rows from invalidated conversations and retain full reads for unknown rows, search, pagination, membership changes, backward activity, contacts and reconnect/overflow.
- Preserve all coalesced invalidation IDs and fence stale search/pagination responses as well as employee/company/navigation changes.
- Scope background reconciliation after a reply to its conversation. No optimistic message rendering, UI strings or schema changes; Arabic catalogs remain unchanged.
- Increment Sales Chatter to 19.0.1.44.10. Eight focused browser cases pass; full server/browser and performance verification remain required.

Files changed:
- __manifest__.py
- models/customer_streams.py
- static/src/workspace.js
- tests/test_workspace.py
- changelog.d/2026-11-30-scoped-inbox-updates.md
