Current changes before commit:

- Accept cashier journals through the common Central sync dispatcher with existing authorization and journal validation.
- Keep optional field warnings on received Cashier headers.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-19-central-sync-v2.md
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py
