8f906c6a5ea7fdfc6863b2f141803b96c6fe70db | Hossam Elsheikh | 2026-12-20 | ab_sales_cashier/show salesperson details to casheir on bills

- Cashiers can see the salesperson on pending sale cards and in the selected bill details.

Files changed:
- `models/ab_sales_cashier_api.py`
- `static/src/cashier/cashier_action.js`
- `static/src/cashier/cashier_action.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-20-cashier-salesperson.md`

Current changes before commit:

- Cashiers with an active PIN session and cashier access for the store can take payments, issue refunds, and count or close the drawer even if another employee handled the last transaction.
- Each payment and refund keeps its original cashier. The handover covers the whole shift and identifies the employee who closed it.

Files changed:
- `models/journal_workflow.py`
- `HANDOVER.md`
- `changelog.d/2026-12-21-shared-drawer.md`

Validation:
- Installed the cashier integration and upgraded `ab_sales_cashier` in an isolated Odoo 19 database. Verified both Arabic catalogs and the translated cashier action.
- Verified payments by two cashiers, a refund, combined totals, employee attribution, and a second shift closed by another cashier.
- Verified rejection of invalid sessions, unauthorized employees, another store, incorrect allocations, and stale counts. Retried payments and handovers without duplicate entries.
