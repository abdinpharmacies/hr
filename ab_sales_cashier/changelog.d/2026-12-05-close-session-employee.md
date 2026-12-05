48dc444c7 | emadco88 | 2026-12-05 | ab_sales_cashier: list only pending returns with a matching same-store sale
- Filtered pending returns using the original local sale.

Current changes before commit:
- Use the cashier's active PIN session to identify the closing employee. Keep that employee read-only and recheck the session and employee before recording a close.

Files changed:
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/models/ab_sales_cashier_close_wizard.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/views/cashier_close_wizard.xml
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/changelog.d/2026-12-05-close-session-employee.md
