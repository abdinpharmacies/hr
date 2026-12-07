Current changes before commit:

- Advertise only read-only Odoo endpoints on stock-ledger branches. Reject retired transport operations before preparing or writing sales and returns.

Files changed:

- `ab_branch_api/README.md`
- `ab_branch_api/__manifest__.py`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/callcenter_services.py`
- `ab_branch_api/models/central_inventory.py`
- `ab_branch_api/models/routing.py`
- `ab_branch_api/i18n/ar.po`
- `ab_branch_api/i18n/ar_001.po`
- `ab_branch_api/changelog.d/2026-12-06-stock-only-branch.md`

c79970972 | emadco88 | 2026-12-06 | ab_branch_api: clarify external reference errors for branch submissions

- Clarified external reference validation and Arabic error messages.

Files changed: `ab_branch_api/README.md`, `ab_branch_api/models/{branch_api,customer_sync,sale_validation}.py`, `ab_branch_api/i18n/{ar,ar_001}.po`, `ab_branch_api/changelog.d/2026-12-06-external-sales-terminology.md`.
