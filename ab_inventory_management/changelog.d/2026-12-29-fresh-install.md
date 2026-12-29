a002baed5 | demo-erp19 | 2026-12-28 | ab_product_source/ UPD uom_category_id uom_sales_id and logic

- Use the batch selling unit as the default for inventory corrections.

Files changed:
- `ab_inventory_management/models/submission.py`

Current changes before commit:

- Skip initializing empty revision histories across existing batches on a fresh installation. Corrections and store confirmations still update the affected batches.

Files changed:
- `ab_inventory_management/models/recount.py`
- `ab_inventory_management/changelog.d/2026-12-29-fresh-install.md`
