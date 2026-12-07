## Current changes before commit:

- Allow the same origin identity and API user on multiple configured replicas.
- Automatically bind a valid physical disk identity on the first authorized
  stock-status check for an empty replica binding. Preserve existing UUID
  bindings and never automatically overwrite an enrolled identity.
- Restrict stock totals to the selected replica's authorized stores.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/models/receiver.py`
- `ab_sales/views/sales_receiver.xml`
- `ab_sales/upgrades/19.0.5.0.2/pre-drop-sales-origin-unique.py`
- `ab_sales/README.md`
- `ab_sales/i18n/{ar.po,ar_001.po}`
- `ab_sales/changelog.d/2026-12-07-shared-replica-identities.md`
