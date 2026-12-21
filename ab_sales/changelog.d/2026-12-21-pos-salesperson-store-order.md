Current changes before commit:

- Show eligible employees from the invoice store first in the POS Actual Salesperson suggestions, while keeping other employees selectable.
- Preserve typed searches, eligibility filters, result limits, and default ordering outside this selector.
- Bump the module version to 19.0.5.1.23.

Files changed:

- ab_sales/models/ab_hr_employee.py
- ab_sales/models/__init__.py
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-21-pos-salesperson-store-order.md
