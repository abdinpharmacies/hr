## Recent relevant commit

- Commit: `a474b6b3`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_sales_cashier: receive cashier entries by shared account ID
- Receive cashier and treasury accounts by shared ID without changing retry identities.

Files changed:

- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/models/journal_mirror.py
- ab_sales_cashier/changelog.d/2026-12-25-cashier-shared-account-ids.md

## Current changes before commit:

- Provide dedicated read-only journal entry and line forms for account information, settlement, handover, and sync details.
- Keep the dedicated Close Reports action and existing journal access unchanged.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/views/journal.xml
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/changelog.d/2026-12-25-reporting-views.md
