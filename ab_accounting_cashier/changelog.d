Current changes before commit:
- Give POS Accountants read-only access to cashier accounts, all journal entry types and lines, and close reports within their company and store scope.
- Keep Accounting Head Cashier review restricted to treasury transfers.

Files changed:
- `__manifest__.py`, `changelog.d`
- `security/record_rules.xml`, `security/cashier_menu_access.xml`

Reference commit: `9e15230b` — demo-erp19 — 2026-12-19
Subject: ab_accounting_cashier/ NEW for linkin cashier with accounting

- New Central-only addon for optional links to the account guide and scoped, read-only treasury transfer review.
- Adds the Accounting Head Cashier and POS Accountant groups. No accounting entry or reconciliation is generated.

Files changed:
- `__init__.py`, `__manifest__.py`
- `models/__init__.py`, `models/cashier_account.py`
- `security/security_groups.xml`, `security/record_rules.xml`, `security/ir.model.access.csv`
- `views/treasury_transfer.xml`
- `i18n/ar.po`, `i18n/ar_001.po`
