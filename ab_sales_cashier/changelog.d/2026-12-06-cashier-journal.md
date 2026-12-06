Current changes before commit:

- Provide the cashier account master and store-scoped journal reports.
- Accept only signed account totals on authenticated handover; verify identity, scope and sequence and deduplicate retries. Retain earlier treasury history.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-cashier-journal.md
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_receiver.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/views/journal.xml
- ab_sales_cashier/views/wallet_handover.xml

bc0d1e470 | emadco88 | 2026-12-05 | ab_sales_cashier/ FIX wallet replication and remove download wallets

- Replaced the separate wallet download with ordinary replication.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-ordinary-wallet-replication.md
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/security/ir.model.access.csv
