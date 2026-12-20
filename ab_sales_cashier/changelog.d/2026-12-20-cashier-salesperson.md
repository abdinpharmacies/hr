89177293c5495013c5281aab1e13cda2db6a0a76 | Hossam Elsheikh | 2026-12-20 | ab_sales_cashier/add change delivery from casheir

- Cashiers can assign or replace the delivery employee on a pending delivery bill before payment.

Files changed:
- `models/ab_sales_cashier_api.py`
- `static/src/cashier/cashier_action.js`
- `static/src/cashier/cashier_action.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-20-delivery-employee.md`

Current changes before commit:

- Show the recorded salesperson below the customer on pending sale cards and in the selected bill details in English and Arabic.
- Keep the salesperson read-only and separate from the delivery employee. Show a dash if the sale has no recorded salesperson. Return bills are unchanged.

Files changed:
- `models/ab_sales_cashier_api.py`
- `static/src/cashier/cashier_action.js`
- `static/src/cashier/cashier_action.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-20-cashier-salesperson.md`

Validation:
- Installed the cashier integration and upgraded `ab_sales_cashier` in an isolated Odoo 19 database. Both Arabic catalogs passed `msgfmt --check-format`.
- Verified both languages in Chrome for ordinary sales, deliveries, missing names, returns, delivery reassignment and reload. Verified cashier access, store isolation and payment without a salesperson through the Odoo API.
