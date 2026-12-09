ce3bb22f | Hossam Elsheikh | 2026-11-23 | ab_hr: simplify replica models and restore default employee kanban

Current changes before commit:

- List working employees in the POS salesperson and delivery selectors. Keep the salesperson cost center requirement.
- Keep a salesperson selected on the bill or use the PIN-session employee in POS, without looking up a removed HR user field.
- Resolve draft ownership through a verified PIN session; a salesperson ID alone cannot grant access.

Files changed:

- ab_sales/models/ab_sales_header.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/ab_sales_pos_draft_slots.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/STOCK_LEDGER.md
- ab_sales/changelog.d/2026-12-09-pos-employee-fields.md

Branch verification: both selectors returned working employees and excluded a
nonworking employee. POS kept the selected salesperson, otherwise used the PIN
employee, and stayed empty without either. An active PIN session for store `1`
found five owned drafts; an employee ID without a PIN, a different service user,
and a draft owned by another employee were denied. The live web bundle `565eb1a`
served both updated domains. No draft or sale was written.
