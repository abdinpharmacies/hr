65130f32 | emadco88 | 2026-12-10 | ab_sales_cashier: allow refunds with an authorized cashier PIN

- Allowed internal users with a store-authorized cashier PIN session to issue eligible refunds without expanding drawer handover access.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-10-pin-cashier-refunds.md
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py

Current changes before commit:

- Show a success message when a payment or refund is saved at the branch and queued to sync with Central.
- Update both Arabic translations; keep sync-attention and stock-reconciliation warnings unchanged.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-10-queued-save-confirmation.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/static/src/cashier/cashier_action.js
