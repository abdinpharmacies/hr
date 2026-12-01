Current changes before commit:

- Preserve the inbox candidate recordset's prefetch context while checking each candidate's existing access and workspace scope.
- Serialize selected candidates through the selected page's shared recordset, retaining batched account and stored-field reads.
- Retain pagination, target grouping, per-record authorization, mutation locks, financial behavior and response fields.
- Add a query-growth regression comparing small and larger inbox pages with a cold ORM field cache, and verify page-only serialization with additional candidates outside the selected page.
- Render a committed reply from the existing targeted detail API before reconciling the full workspace in the background. Preserve the delta cursor so intervening incoming messages cannot be skipped, and guard responses and background errors by session, company, navigation and target.
- Emit the queued-render timing marker only when canonical reply data has been read and inserted into the current thread.
- Keep read-only detail scopes cached only for the current request, and verify session revocation is rechecked by a later detail request.
- Increment the patch version to 19.0.1.44.7. Source UI strings and both Arabic catalogs remain unchanged.

Files changed:
- __manifest__.py
- models/customer_streams.py
- models/workspace.py
- static/src/workspace.js
- tests/test_workspace.py
- changelog.d/2026-11-30-inbox-batch-prefetch.md
