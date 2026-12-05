Current changes before commit:

- Use the local sale ID for return origins. Preserve the E-Plus invoice number for external posting, recovery, and historical review.
- On upgrade from the deployed layout, map only unique same-store serials or verified native links. Log unresolved historical return IDs and abort on conflicting native links.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-05-return-origin.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/migrations/19.0.3.2.0/pre-return-origin.py
- ab_sales/models/ab_sales_header.py
- ab_sales/models/ab_sales_header_backend.py
- ab_sales/models/ab_sales_return_backend.py
- ab_sales/models/ab_sales_return_header.py
- ab_sales/models/ab_sales_return_header_replication_trans_inherit.py
- ab_sales/models/ab_sales_return_router.py
- ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py
- ab_sales/models/offline_sales.py
- ab_sales/views/ab_sales_return.xml
- ab_sales/views/sales_header.xml

808c1ac9a | emadco88 | 2026-12-05 | ab_sales/ FIX inventory lookup and treat unkown as zero stock

- Use scoped catalog snapshots for POS balances.

Files changed:

- ab_sales/changelog.d/2026-12-05-unknown-stock-shortage.md
- ab_sales/models/local_shortage.py
- ab_sales/models/offline_inventory.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_balance_refresh.js
- ab_sales/static/src/pos/zz_pos_unavailable_reason_patch.js
