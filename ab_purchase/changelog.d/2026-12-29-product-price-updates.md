bcb88c50 | hager yasser | 2026-12-28 | - fix(ab_purchase): translate pending inventory and source detail screens

- Added Arabic labels for pending inventory and stock source details.

Current changes before commit:

- Record each confirmed selling price increase from the purchase invoice dialog, including changes made before submission. Save the actor, time, product, unit, old and new prices, invoice number and status in the same transaction.
- Give Purchase Managers a read-only Product Price Updates report with search and grouping in English and Arabic. Direct product edits and past changes are outside this report.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/models/__init__.py
- ab_purchase/models/ab_product_price_updates.py
- ab_purchase/models/price_confirmation.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/views/ab_product_price_updates.xml
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/changelog.d/2026-12-29-product-price-updates.md

Verification:

- The isolated module upgrade passed. ORM checks covered elevated data entry, manager and operator permissions, selection, stale retries, multiple products, conflict exclusion, historical values, manual edits and rollback. Both catalogs passed msgfmt --check-format.
- On erp19, verified version 19.0.1.0.8, menu access, read-only permissions, all three report views, grouping and English and Arabic labels. Odoo saved the purchase upgrade before the dependent upgrade failed on a duplicate Batches list view in ab_inventory_management. Odoo also reported invalid Arabic catalogs in ab_sales.
