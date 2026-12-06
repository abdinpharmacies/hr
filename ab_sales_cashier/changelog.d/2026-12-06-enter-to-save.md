Current changes before commit:

- Press Enter in an account amount to save a valid payment or refund once. Invalid allocations remain open for correction.

Files changed:
- ab_sales_cashier/changelog.d/2026-12-06-enter-to-save.md
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml

59d61d522 | emadco88 | 2026-12-06 | ab_sales_cashier/ UPD save bill

- Display signed tender differences and calculate cash change in the allocation dialog.

Files changed:
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-cashier-tender.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/static/src/cashier/tender.scss
