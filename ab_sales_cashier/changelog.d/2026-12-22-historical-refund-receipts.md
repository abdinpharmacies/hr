bd286f69 | Hossam Elsheikh | 2026-12-22 | ab_sales_cashier/Added collect_to_ids as a self-referencing Many2many field on ab_sales_cashier_account

- Added wallet collection targets.

Files changed:
- ab_sales_cashier/changelog.d/2026-12-22-collect-to-field.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/journal.py

Current changes before commit:

- Match historical refunds against the new return audit receipt and verify the amount without importing the original bill.

Files changed:
- ab_sales_cashier/changelog.d/2026-12-22-historical-refund-receipts.md
- ab_sales_cashier/models/journal_mirror.py
