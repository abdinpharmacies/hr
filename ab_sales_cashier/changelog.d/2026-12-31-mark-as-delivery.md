3829e09a | emadco88 | 2026-12-31 | ab_sales_cashier/FEAT: require confirmation before closing cashier with pending invoices

- Show pending sales and returns before opening the closing window and require confirmation to continue.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-31-pending-close.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.xml

Current changes before commit:

- Let cashiers mark a pending sale as delivery by choosing an active, working employee. Save the flag and assignment together and refresh the invoice details and list.
- Keep Change Delivery for existing deliveries and reject changes if the sale was settled or its delivery details changed during selection.
- Provide English and Arabic labels and validation messages.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-31-mark-as-delivery.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.xml
