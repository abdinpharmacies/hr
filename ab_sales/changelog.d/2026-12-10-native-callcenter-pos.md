# Route Call Center POS through Branch

Previous module commit: 04a8c5cc | Alhassan Hossny | 2026-12-08 | ab_sales/fix: label product balance button

Current changes before commit:

- Use native Branch stock, customer, sale, and return endpoints. Keep local drafts and mirror Branch document and cashier status.
- Pin the first request identity and payload, check status before retries, and preserve historical E-Plus invoices.
- Use Branch balances and completed-day sales by product code, including products without E-Plus IDs.
- Keep the Bill Wizard and Arabic interface aligned with Branch invoice, refund, and cashier states.

Validation:

- A targeted Odoo 19 upgrade passed in a disposable database. The adapter smoke test covered a lost response after Branch commit, a definite connection failure before dispatch, legacy-request locking, cashier refund status, stock without E-Plus IDs, and paged daily sales. Both Arabic catalogs passed format checks and the Branch Connection view was verified in ar_001.

Files changed:

- `ab_sales/BRANCH_API_WORKFLOW.md`
- `ab_sales/__manifest__.py`
- `ab_sales/changelog.d/2026-12-10-native-callcenter-pos.md`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/models/ab_product_balance_wizard.py`
- `ab_sales/models/ab_product_inherit.py`
- `ab_sales/models/ab_sales_all_store_balance.py`
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/ab_sales_branch_rpc_config.py`
- `ab_sales/models/ab_sales_per_day.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_return_ui_api.py`
- `ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py`
- `ab_sales/models/bill_corrections.py`
- `ab_sales/models/branch_services.py`
- `ab_sales/models/local_bills.py`
- `ab_sales/static/src/bill_wizard/bill_wizard_action.xml`
- `ab_sales/static/src/pos/pos_action.js`
- `ab_sales/static/src/pos/pos_action.xml`
- `ab_sales/static/src/pos/store_balance_rows.xml`
- `ab_sales/static/src/sales_return/ab_sales_return_ui_api.js`
- `ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml`
- `ab_sales/views/ab_sales_branch_rpc_config_views.xml`
- `ab_sales/views/product_store_balance_qweb.xml`
- `ab_sales/views/sales_header.xml`
