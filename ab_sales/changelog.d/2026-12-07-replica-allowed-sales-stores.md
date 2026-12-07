## Current changes before commit:

- Use the selected replica's Allowed Sales Stores as the only configured
  store list for branch sales, enrollment, and stock API calls. Keep the
  existing API user, role, identity, and company checks.
- Remove user-store record rules while retaining the standard Sales ACLs
  and stock workflow checks.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/models/receiver.py`
- `ab_sales/security/rules_sales.xml` (removed)
- `ab_sales/README.md`
- `ab_sales/changelog.d/2026-12-07-replica-allowed-sales-stores.md`
