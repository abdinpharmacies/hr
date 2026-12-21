540626f6d0ca41824f2aaa30be347462297aba15 | Hossam Elsheikh | 2026-12-21 | ab_sales_cashier/ Any authorized cashier can now use and close the same store’s drawer. Individual employee attribution and PIN access checks remain intact.

- Authorized cashiers can share a drawer and close a shift that includes another employee's transactions.

Files changed:
- `HANDOVER.md`
- `models/journal_workflow.py`
- `changelog.d/2026-12-21-shared-drawer.md`

Current changes before commit:

- Show the salesperson's HR code beside their name on sale cards and in bill details. Use the barcode if the HR code is missing.
- Show the invoice type on cards and details using the bill wizard's priority for contracts, promotions and deliveries. Label ordinary sales and returns explicitly.
- Let the cashier print 1–10 copies per job. Each dialog starts at one copy and preview shows one receipt.
- Show each posted payment or refund method and its amount on A4 and 80 mm cashier receipts. Read the authorized bill and its journal entries again when printing. Unpaid bills have no payment section.

Files changed:
- `__manifest__.py`
- `models/ab_sales_cashier_api.py`
- `static/src/cashier/cashier_action.js`
- `static/src/cashier/cashier_action.xml`
- `views/cashier_receipt.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-21-cashier-receipts.md`

Validation:
- Installed the cashier integration and upgraded the module in an isolated Odoo 19 database. Checked English and Arabic in Chrome and validated both Arabic catalogs.
- Verified permissions, store isolation, cash, Visa, split payments, refunds, pending bills and repeated payments. Rendered a thermal ESC/POS file and an A4 PDF.
- Simulated printer dispatch to verify copy counts and stopping on partial failure without posting another payment.
