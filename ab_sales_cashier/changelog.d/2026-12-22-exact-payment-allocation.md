fb12e2ed4e32f6e1dc04f4e0b5c572ea387870bd | hager yasser | 2026-12-20 | ab_sales_cashier/FIX: round payment and refund totals to store currency precision

- Calculate the amount due using the store currency when settling payments and refunds.

Files changed:
- `models/journal_workflow.py`
- `changelog.d/2026-12-20-settlement-currency-rounding.md`

Current changes before commit:

- Require payment account amounts to match the bill total before saving. Highlight the amount inputs as soon as their sum exceeds the total.
- Add a Full amount button to each payment account that assigns the bill total to that account and sets the others to zero.

Files changed:
- `static/src/cashier/drawer_dialog.js`
- `static/src/cashier/drawer_dialog.xml`
- `static/src/cashier/tender.scss`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-22-exact-payment-allocation.md`

Validation:
- Upgraded the module in an isolated Odoo 19 database and checked both Arabic catalogs with `msgfmt --check-format`.
- Verified exact, short, excessive, and invalid totals, keyboard and Full amount actions, and refund dialog behavior in Chrome. Checked the Arabic labels and mobile layout.
- Verified payment and refund account options for an authorized cashier session and rejection of refund account options without a session.
