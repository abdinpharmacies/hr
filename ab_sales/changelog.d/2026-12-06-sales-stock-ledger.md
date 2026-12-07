Current changes before commit:

- Post opted-in store sales and verified batch returns to the existing inventory ledger.
- Deliver stock operations and purchase receipt confirmations through the durable Branch queue.
- Use Central batch prices online, distinguish permission errors from outages, and keep the all-store button live-only.
- Add scoped stock operator permissions and an administrator-only offline switch.
- Show Central and Branch connection state in the POS store header without exposing the legacy Details panel or its IP address.
- Allow a separate encrypted stock credential without changing master replication credentials.
- Keep store checks working for POS users when optional department assignment fields are absent.
- Remove direct external sales, return, customer, stock and status transport. Unconfigured stores cannot post sales.
- Read POS stock from verified ledger movements and request all-store stock from Central only.
- Keep saved invoice history visible; exclude historical pending documents from the live POS and posting queues.
- Confirm Branch and Central stock in the same POS submission when connected. Keep the same durable sale identity for outages; do not fall back after Central denies access.
- Show the lower of verified Central and Branch quantities while connected and refresh displayed availability after a sale.
- Allow authorized POS delivery to confirm stock after the invoice becomes read-only, without granting edits to pending or saved invoices.
- Use the signed-in employee's Branch permissions for purchase receipt approval. Keep the receipt pending if a batch is missing or differs from Central.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/data/ir_cron.xml`
- `ab_sales/models/__init__.py`
- `ab_sales/models/ab_product_balance_wizard.py`
- `ab_sales/models/ab_product_inherit.py`
- `ab_sales/models/ab_sales_header.py`
- `ab_sales/models/ab_sales_inventory.py`
- `ab_sales/models/ab_sales_line.py`
- `ab_sales/models/ab_sales_per_day.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_pos_balance_refresh.py`
- `ab_sales/models/ab_sales_pos_customer.py`
- `ab_sales/models/ab_sales_pos_draft_slots.py`
- `ab_sales/models/ab_sales_return_header.py`
- `ab_sales/models/ab_sales_return_router.py`
- `ab_sales/models/ab_sales_return_ui_api.py`
- `ab_sales/models/ab_sales_ui_api.py`
- `ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py`
- `ab_sales/models/offline_inventory.py`
- `ab_sales/models/offline_sales.py`
- `ab_sales/models/purchase_receipt.py`
- `ab_sales/models/stock_ledger.py`
- `ab_sales/models/store_totals.py`
- `ab_sales/security/groups_sales.xml`
- `ab_sales/security/ir.model.access.csv`
- `ab_sales/security/rules_sales.xml`
- `ab_sales/static/src/pos/purchase_receipt_dialog.js`
- `ab_sales/static/src/pos/pos_action.js`
- `ab_sales/static/src/pos/pos_action.xml`
- `ab_sales/static/src/sales_return/ab_sales_return_ui_api.js`
- `ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml`
- `ab_sales/views/ab_sales_per_day.xml`
- `ab_sales/views/ab_sales_return.xml`
- `ab_sales/views/product_store_balance_qweb.xml`
- `ab_sales/views/sales_header.xml`
- `ab_sales/views/stock_ledger.xml`
- Removed: `ab_sales/models/{ab_sales_header_backend,ab_sales_inventory_backend,ab_sales_per_day_backend,ab_sales_per_day_sync_wizard,ab_sales_pos_backend,ab_sales_return_backend,ab_sales_return_header_replication_trans_inherit,ab_sales_return_uom_repair,ab_sales_ui_store_status,ab_sales_unavailable_reason_required,external_connector,local_shortage}.py`, `ab_sales/static/src/pos/{return_form_buttons.xml,shortage_dialog.js,shortage_dialog.xml}`, and `ab_sales/views/ab_sales_return_server_action.xml`.
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/changelog.d/2026-12-06-sales-stock-ledger.md`

5f3a1ab1d | emadco88 | 2026-12-06 | ab_sales: clarify external sales references and submission messages

- Clarified which sales references and statuses refer to the external system.

Files changed: existing `ab_sales` sales and return models, POS, views and translations.
