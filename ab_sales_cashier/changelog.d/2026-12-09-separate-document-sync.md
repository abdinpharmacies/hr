3ce2ffa7 | demo-erp19 | 2026-12-08 | ab_sales/ UPD inherit stock and cashier API roles for Settings administrators

Current changes before commit:

- Accept posted Branch payments and refunds by their linked document identity and set the Central status in the same transaction.
- Keep the legacy cashier contract and shift-close recovery intact.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-09-separate-document-sync.md
- ab_sales_cashier/models/journal_mirror.py
