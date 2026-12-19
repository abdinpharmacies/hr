Current changes before commit:
- New Central-only addon for optional links to the account guide and scoped, read-only treasury transfer review.
- Adds the Accounting Head Cashier and POS Accountant groups. No accounting entry or reconciliation is generated.

Files changed:
- `__init__.py`, `__manifest__.py`
- `models/__init__.py`, `models/cashier_account.py`
- `security/security_groups.xml`, `security/record_rules.xml`, `security/ir.model.access.csv`
- `views/treasury_transfer.xml`
- `i18n/ar.po`, `i18n/ar_001.po`
