Current changes before commit:
- Compare Saved, Pending Store and Pending Main independently by branch and product with expandable batch and expiry details.
- Filter any combination of these statuses, defaulting to Saved. Pending quantities remain separate from sellable balances.
- Include status on both Excel reports and split large batch exports across worksheets.
- Filter by branches, products, batch number, expiry range and batch balance. The Product Groups input is temporarily hidden.
- Show smallest and sales units, flag unavailable conversions and export totals and batches to Excel.
- Provide an independent Branch Inventory Report Viewer role, private results and Arabic translations.

Files changed:
- ab_inventory_report/__init__.py
- ab_inventory_report/__manifest__.py
- ab_inventory_report/changelog.d
- ab_inventory_report/i18n/ar.po
- ab_inventory_report/i18n/ar_001.po
- ab_inventory_report/models/__init__.py
- ab_inventory_report/models/inventory_report.py
- ab_inventory_report/security/ir.model.access.csv
- ab_inventory_report/security/record_rules.xml
- ab_inventory_report/security/security_groups.xml
- ab_inventory_report/static/src/batches.js
- ab_inventory_report/static/src/batches.xml
- ab_inventory_report/views/menus.xml
