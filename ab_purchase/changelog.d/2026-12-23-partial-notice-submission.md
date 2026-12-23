724c363f | Hossam Elsheikh | 2026-12-14 | ab_purchase/FEAT: Separate Purchase Approval from Data Entry for invoice and notice submission and stock release

- Require Purchase Approval for submitting invoices and notices and releasing stock.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-14-purchase-approval.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_je_header_delegate_common.py
- ab_purchase/models_accounting/ab_accounting_je_inherit.py
- ab_purchase/models_accounting/ab_purchase__header_inherit.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/security/security_groups.xml
- ab_purchase/views/ab_inventory_header_inherit.xml
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_notice_header.xml

Current changes before commit:

- Allow partial submission after Get All Lines. Only rows with a quantity or bonus contribute to totals and post stock or accounting entries.
- Require at least one entered row and reject negative quantities or bonuses in English and both Arabic locales.
- Preserve totals for historical zero-quantity rows that have a recorded stock movement.

Files changed:

- ab_purchase/changelog.d/2026-12-23-partial-notice-submission.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py

Verification:

- Ran read-only Odoo checks against a Central draft with simulated quantities and captured stock and journal calls. Checked empty, negative, excessive and bonus-only quantities, Purchase Approval access, historical totals and the active Arabic translation.
- Checked the format of both Arabic catalogs.
