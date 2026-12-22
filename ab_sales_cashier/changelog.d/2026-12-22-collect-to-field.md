5b25b4f200485ebeb1fded6e039a569900f52936 | Hossam Elsheikh | 2026-12-22 | ab_sales_cashier: Enforce exact payment totals and add full-amount buttons

- Require the exact bill total and let the cashier assign it to a single account with one button.

Files changed:
- `changelog.d/2026-12-22-exact-payment-allocation.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `static/src/cashier/drawer_dialog.js`
- `static/src/cashier/drawer_dialog.xml`
- `static/src/cashier/tender.scss`

Current changes before commit:

- Add the `collect_to_ids` field to Cashier Accounts to store transfer destinations.

Files changed:
- `models/journal.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-22-collect-to-field.md`

Validation:
- Upgraded the Branch module on an isolated Odoo 19 database. Verified empty, multiple, and removed destinations, one-way links, account access, and English and Arabic field labels.
