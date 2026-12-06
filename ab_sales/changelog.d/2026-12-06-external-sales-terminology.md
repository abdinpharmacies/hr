Current changes before commit:

- Use external references and external sales system terminology on invoices, returns, submission errors and stock information.

Files changed:
- ab_sales/changelog.d/2026-12-06-external-sales-terminology.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_product_inherit.py
- ab_sales/models/ab_replica_db_inherit.py
- ab_sales/models/ab_sales_header.py
- ab_sales/models/ab_sales_header_backend.py
- ab_sales/models/ab_sales_inventory.py
- ab_sales/models/ab_sales_inventory_backend.py
- ab_sales/models/ab_sales_inventory_report.py
- ab_sales/models/ab_sales_line.py
- ab_sales/models/ab_sales_per_day.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/ab_sales_pos_backend.py
- ab_sales/models/ab_sales_pos_balance_refresh.py
- ab_sales/models/ab_sales_pos_customer.py
- ab_sales/models/ab_sales_return_backend.py
- ab_sales/models/ab_sales_return_header.py
- ab_sales/models/ab_sales_return_header_replication_trans_inherit.py
- ab_sales/models/ab_sales_return_line.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/external_connector.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.xml
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/return_form_buttons.xml
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/views/ab_sales_return.xml
- ab_sales/views/product_store_balance_qweb.xml
- ab_sales/views/sales_header.xml

acdb2d76d | emadco88 | 2026-12-05 | ab_sales/ FIX turn off auto-encrypt  ab_central_branch_connection.api_key

- ab_sales/ FIX turn off auto-encrypt  ab_central_branch_connection.api_key.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-05-manual-central-key.md
- ab_sales/models/offline_inventory.py
