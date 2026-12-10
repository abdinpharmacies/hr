625b55fb | emadco88 | 2026-12-08 | ab_sales_cashier/ UPD allow PIN-authorized internal users to collect payments

Current changes before commit:

- Use one sync state on posted cashier journals and keep close review separate.
- Collect and refund against frozen posted totals without relying on a stock event or Central connectivity.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-09-separate-document-sync.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/static/src/cashier/cashier_action.js
