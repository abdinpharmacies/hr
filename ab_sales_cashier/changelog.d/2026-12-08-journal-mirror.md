5a2b7e27 | demo-erp19 | 2026-12-07 | ab_sales_cashier/ UPD Support HDD journal identities and retain company rules

Current changes before commit:

- Import full Branch cashier journal entries with their wallet allocations, refunds and stable references.
- Record shift closes immediately and calculate Short/Over from posted detail through the cutoff, without counting historic summary lines again.

Files changed:

- ab_sales_cashier/README.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-08-journal-mirror.md
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py
- ab_sales_cashier/models/journal_receiver.py
- ab_sales_cashier/views/journal.xml
