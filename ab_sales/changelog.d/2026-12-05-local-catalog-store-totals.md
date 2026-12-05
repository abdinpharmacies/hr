222a7821c | emadco88 | 2026-12-05 | ab_sales/ UPD Reconcile local shortages against Central batches without double deduction

Current changes before commit:
- Keep catalog browsing local, defer printer setup, and refresh a single selected product on demand.
- Show live or timestamped cached store totals. Expose the zero-stock tab only when requested; toggling tabs does not fetch stock again.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/models/__init__.py
- ab_sales/models/offline_inventory.py
- ab_sales/models/store_totals.py
- ab_sales/security/ir.model.access.csv
- ab_sales/static/src/add_products/add_products_action.js
- ab_sales/static/src/add_products/barcode_scan_form.js
- ab_sales/static/src/add_products/product_card.xml
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action_sales_line_balance.xml
- ab_sales/static/src/pos/pos_balance_refresh.js
- ab_sales/static/src/pos/pos_search_product_card.xml
- ab_sales/static/src/pos/store_totals_dialog.js
- ab_sales/static/src/pos/store_totals_dialog.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-05-local-catalog-store-totals.md
