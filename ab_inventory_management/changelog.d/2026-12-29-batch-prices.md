7dcb4c21 | demo-erp19 | 2026-12-27 | ab_inventory_management/batch-only corrections, optional product impact review with manager warning, restored batch search, and early affected-branch preview

- Restored batch selection and showed affected stores before correction submission.

Files changed:
- `ab_inventory_management/models/submission.py`
- `ab_inventory_management/static/src/correction_form.js`
- `ab_inventory_management/static/src/correction_form.xml`

51f5aaf1 | demo-erp19 | 2026-12-29 | ab_inventory_management/ UPD batch price update

- Select matching batches across pages in Batch Corrections.
- Let Settings administrators review and submit single or pasted selling-price changes from Batches. Send the correction to the enrolled Branch for stores that already received the batch, and use the new price on future receipts.
- Use Receive Branch Sales and the store's Branch enrollment for price delivery in place of a separate replica list.

Files changed:
- `ab_inventory_management/__manifest__.py`
- `ab_inventory_management/changelog.d/2026-12-29-batch-prices.md`
- `ab_inventory_management/i18n/ar.po`
- `ab_inventory_management/i18n/ar_001.po`
- `ab_inventory_management/models/__init__.py`
- `ab_inventory_management/models/batch_price.py`
- `ab_inventory_management/models/correction.py`
- `ab_inventory_management/models/submission.py`
- `ab_inventory_management/static/src/batch_price.js`
- `ab_inventory_management/static/src/batch_price.xml`
- `ab_inventory_management/static/src/correction_form.js`
- `ab_inventory_management/static/src/correction_form.xml`
- `ab_inventory_management/views/batch_price_views.xml`
- `ab_inventory_management/views/correction.xml`
- `ab_inventory_management/views/menus.xml`

aad57646f | demo-erp19 | 2026-12-29 | ab_inventory_management/ FIX batch selling-price corrections

- Allow selling-price updates when a correction affects another batch of the same product.
- Continue blocking price edits when the target batch has an open correction or an open unit correction affects the entire product.
- Apply the selling-price correction to batches from submitted purchases that have no stock movements.

Files changed:
- `ab_inventory_management/changelog.d/2026-12-29-batch-prices.md`
- `ab_inventory_management/models/batch_price.py`
- `ab_inventory_management/models/submission.py`

Current changes before commit:

- Allow repeated upgrades by replacing the Batches action's list and form view bindings without creating duplicates.

Files changed:
- `ab_inventory_management/__manifest__.py`
- `ab_inventory_management/changelog.d/2026-12-29-batch-prices.md`
- `ab_inventory_management/views/batch_price_views.xml`
