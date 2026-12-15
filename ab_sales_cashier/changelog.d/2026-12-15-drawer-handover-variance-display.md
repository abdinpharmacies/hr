Current changes before commit:

- Show shortages in red and overages in green parentheses in the drawer handover receipt. Display a dash wherever there is no amount for the column.
- Translate the Short and Over headings for both Arabic locales.

Files changed:

- `ab_sales_cashier/static/src/cashier/drawer_dialog.xml`
- `ab_sales_cashier/i18n/ar.po`
- `ab_sales_cashier/i18n/ar_001.po`
- `ab_sales_cashier/changelog.d/2026-12-15-drawer-handover-variance-display.md`

67fdb1f7 | emadco88 | 2026-12-10 | Post balanced cashier handover entries on Branch

- Post balanced variance and treasury transfer entries when a cashier confirms a drawer handover on Branch.

Files changed:

- `ab_sales_cashier/HANDOVER.md`
- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/changelog.d/2026-12-10-balanced-handover.md`
- `ab_sales_cashier/i18n/ar.po`
- `ab_sales_cashier/i18n/ar_001.po`
- `ab_sales_cashier/models/journal_workflow.py`
- `ab_sales_cashier/static/src/cashier/drawer_dialog.xml`
- `ab_sales_cashier/static/src/cashier/handover_draft_cache.js`
