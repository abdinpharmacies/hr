# Use connected stores for callcenter sales

Previous module commit: 04a8c5cc | Alhassan Hossny | 2026-12-08 | ab_sales/fix: label product balance button

Current changes before commit:

- Select active, sales-enabled stores with active Branch Connections for new sales, returns, inventory, and branch API requests; deny empty scopes.
- Default to the first eligible store by name and ID, and retain an eligible store selected in a POS draft session.
- Keep historical bill visibility independent of the local Replica DB store list and show the specific POS empty-state message.
- Preserve the other current native Branch POS changes documented in the module's December 10 and December 13 changelog entries.

Validation:

- Store 27 is eligible in the current callcenter data; empty connection scope denies inventory and remote authorization. Focused Odoo checks confirmed sales, return, POS, and historical bill scopes.
- The targeted `ab_sales` and `ab_employee_access_sales` upgrade completed on isolated ports 5069/5072. Arabic module menus differ from English and both catalogs pass `msgfmt --check-format`.

Files changed:

- `ab_sales/BRANCH_API_WORKFLOW.md`
- `ab_sales/models/ab_sales_header.py`
- `ab_sales/models/ab_sales_return_header.py`
- `ab_sales/models/ab_sales_inventory.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_pos_draft_slots.py`
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/branch_services.py`
- `ab_sales/models/local_bills.py`
- `ab_sales/static/src/pos/pos_action.js`
