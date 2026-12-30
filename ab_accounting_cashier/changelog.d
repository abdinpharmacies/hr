Reference commit: 4fb9963b2589c31c2b12ec71aa5b168b58b246d7 — demo-erp19 — 2026-12-19
Subject: ab_accounting_cashier: Allow POS Accountants to review cashier journals
- Preserve POS accountant read access and existing treasury-transfer review.
Files changed: __manifest__.py, changelog.d, security/record_rules.xml, security/cashier_menu_access.xml.

Current changes before commit:
- Move the previous shift-report calculations, classification and Excel exporter from ab_sales_cashier into this addon.
- Add permanent ab_accounting_cashier_report and result rows, date-period extraction and immutable saved results without automatic deletion.
- Derive variances from handover payment-account lines and incoming sales from the complete shift membership; preserve saved expected/declared balances.
- Add the Cashier Accounting launcher and a matching 21-column Excel export; manual review inputs remain in Excel.
- Preserve existing account links, transfer review and company/store source restrictions, with matching restrictions on stored snapshots.
- Add Arabic translations and usage/verification documentation.
Files changed: __init__.py, __manifest__.py, models/__init__.py, models/close_reporting.py, models/shift_report.py, report/__init__.py, report/shift_close_xlsx.py, report/shift_close_xlsx.xml, views/shift_report.xml, security/ir.model.access.csv, security/record_rules.xml, i18n/ar.po, i18n/ar_001.po, README.md, changelog.d.
