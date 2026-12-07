## Current changes before commit:

- Keep legacy cashier journal identities unchanged. For disk-bound replicas,
  include the authenticated replica serial in the journal identity so two
  replicas with the same disk serial do not share a journal origin.

Files changed:

- `ab_sales_cashier/controllers/handover.py`
- `ab_sales_cashier/changelog.d/2026-12-07-cashier-disk-origin.md`
