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


Current correction after 438ba8c6 — hager yasser — 2026-12-30
Original subject: feat(ab_accounting_cashier): add permanent shift reports and Excel export
- Route the main report directly to existing posted handovers, with a From/To filter dialog and readonly list/form; no report creation or generation step.
- Recognize exact existing Visa/فيزا and wallet labels without requiring a new saved category.
- Keep incomplete/unclassified rows visible with warnings and export missing expected/declared amounts as blanks rather than blocking an entire period.
- Preserve existing saved period reports and journal/company/store protections.
Files changed: __manifest__.py, models/__init__.py, models/close_reporting.py, models/period_filter.py, views/live_report.xml, report/shift_close_xlsx.py, security/ir.model.access.csv, i18n/ar.po, i18n/ar_001.po, README.md, changelog.d.

Verification: upgraded ab_accounting_cashier on isolated Central database codex_accounting_shift_20261230 using ports 5069/5072. Passed the From/To dialog (inclusive Cairo dates, no report creation), direct readonly action/view routing, Visa/فيزا aliases, posted handover variances, full-shift sales, mixed pending/received/unclassified exports, blank missing figures with notes, POS export/public denial, runtime Arabic UI and PO format checks. Original saved-report models and their data remain unchanged. No live database upgrade or browser test performed.


Current changes before commit — template layout and native filtering
Reference commit: 166d750a — hager yasser — 2026-12-30
Original subject: fix(ab_accounting_cashier): show existing shift closings with period filtering
- Match the supplied drawer-handover workbook's font, fills, borders, widths, row heights, RTL, date/number formats and conditional colours using data-free style metadata.
- Show all 21 sheet columns in the live report, including readonly placeholders for manual Excel inputs.
- Remove the period toolbar button and its dialog views/actions; use the native Period date filter and Closing Date custom range.
- Keep financial calculations, incomplete-data handling and existing access restrictions unchanged.
Files changed: __manifest__.py, models/close_reporting.py, report/shift_close_xlsx.py, report/sheet_layout.json, views/live_report.xml, i18n/ar.po, i18n/ar_001.po, README.md, changelog.d.
Verification: targeted upgrade and automated template/style comparison on codex_accounting_shift_20261230. Passed all 21 headers and visible Odoo columns, fonts/fills/borders/alignments/number formats, effective widths, row height, RTL/print settings, native period filter and removal of its button, with calculation/access regression tests.


Current changes before commit — explicit Custom Period filter
Reference commit: 7096a7f4 — hager yasser — 2026-12-30
Original subject: fix(ab_accounting_cashier): match drawer handover sheet layout
- Add a Custom Period entry directly inside Filters, opening the native Closing Date between editor with timezone-aware day defaults.
- Scope the custom SearchModel to the cashier live list through its own view registration; ordinary filters and other screens are unchanged.
- Add Arabic translations, the backend asset declaration and usage documentation.
Files changed: __manifest__.py, static/src/custom_period.js, views/live_report.xml, i18n/ar.po, i18n/ar_001.po, README.md, changelog.d.
Verification: isolated module upgrade, native view registration and actual Odoo backend JS bundle compilation passed. JavaScript behavior tests cover the custom filter, both date inputs, Cairo/New York defaults, apply callback, existing-filter preservation and ordinary-filter delegation.
