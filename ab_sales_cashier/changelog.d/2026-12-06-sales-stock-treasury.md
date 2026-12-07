Current changes before commit:

- Install Central treasury without `ab_central_sync`.
- Authenticate cashier handover as the API-key owner using the `ab_sales` replica and store scope.
- Use the new sales request replica reference when checking reported payments.

Files changed:

- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/controllers/handover.py`
- `ab_sales_cashier/models/handover.py`
- `ab_sales_cashier/changelog.d/2026-12-06-sales-stock-treasury.md`

dda762ec6 | emadco88 | 2026-12-06 | ab_sales_cashier: clarify the missing external store reference message

- Clarified the missing store reference validation.

Files changed: existing Central cashier API, translations and changelog.
