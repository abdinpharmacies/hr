b5a2dccc | demo-erp19 | 2026-12-17 | ab_inventory: Own the pending stock view and inventory destination

- Define the existing inventory header destination in Inventory without changing stored values.
- Share the Pending Stock view and group current ledger balances by inventory header and batch.
- Translate the shared screen in both Arabic languages.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory_header.py
- ab_inventory/static/src/pending_stock.js
- ab_inventory/static/src/pending_stock.xml

Current changes before commit:

- Show the original posted purchase quantity in stock units on the Product Source list and form, alongside the entered invoice quantity.
- Use purchase-aware stock conversion on movements and Pending Main edits while retaining the exact default for other documents.

Files changed:

- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/ab_product_source_inherit.py
- ab_inventory/views/ab_product_source_inherit.xml

620a699b | demo-erp19 | 2026-12-19 | MAJOR UPD add json_metadata and json_message to synced headers

- Retain synchronized source metadata and import warnings on inventory headers without changing stock posting rules.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory_header.py

3239bda1 | demo-erp19 | 2026-12-16 | ab_inventory/ FIX qty to decimal

- Support fractional stock quantities in inventory movements and reports.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/models/ab_inventory.py
- ab_inventory/report/ab_inventory_balance_report.py
- ab_inventory/report/ab_inventory_period_report.py

4d549761 | demo-erp19 | 2026-12-08 | ab_inventory UPD improve pending inventory access and movement details

- Improved pending inventory role access and store-scoped movement details.

Files changed:
- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/models/ab_inventory.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/security/ir.model.access.csv
- ab_inventory/views/ab_inventory_header.xml

Recent commit: 84a79a12a | Hossam Elsheikh | 2026-12-02 | ab_inventory/refactoring

43af8349 | emadco88 | 2026-11-09 | migrate19 INIT

- Added the migrate purchase inventory ledger and historical document references.

Files changed:

- ab_inventory/__init__.py
- ab_inventory/__manifest__.py
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory.py
- ab_inventory/models/ab_inventory_header.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/ab_product_inherit.py
- ab_inventory/models/ab_product_source_inherit.py
- ab_inventory/models/ab_product_source_pending.py
- ab_inventory/security/ir.model.access.csv
- ab_inventory/static/description/icon.png
- ab_inventory/views/ab_inventory_header.xml
- ab_inventory/views/ab_product_source_inherit.xml
- ab_inventory/views/ab_product_source_pending.xml
- ab_inventory/views/menus.xml

d4ad6749 | Hossam Elsheikh | 2026-12-01 | ab_inventory: Expose store-scoped stock movements and balance reports

- Added store-scoped stock reports.

Files changed:

- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory_process.py

# ab_inventory

b3b2d879 | hossam elsheikh | 2026-12-01 | ab_inventory: Use recorded batch conversions for stock movements

- Used recorded batch conversions when posting stock.

Files changed:

- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/ab_product_inherit.py
- ab_inventory/models/ab_product_source_inherit.py
- ab_inventory/models/ab_product_source_pending.py

Previous recorded changes:

- Include all saved movements in the live store’s physical balance report.

Files changed:

- ab_inventory/changelog.d
- ab_inventory/models/ab_inventory_process.py

Current changes before commit:

- Remove the Central user Inventory Stores field and its store-only rules.
- Inventory reports allow users to choose a store and continue to use Odoo
  model permissions and remaining record rules.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/res_users.py (removed)
- ab_inventory/report/ab_inventory_balance_report.py
- ab_inventory/report/ab_inventory_period_report.py
- ab_inventory/security/record_rules.xml
- ab_inventory/views/res_users_inventory.xml (removed)
- ab_inventory/changelog.d

2db7efbb | demo-erp19 | 2026-12-07 | ab_inventory/ UPD Remove Central user store assignments

Current changes before commit:

- Inventory readers can open Pending Inventory and read its batch details.
- Keep receiving and returning stock to main under the existing administrator workflow.
- Show the destination store on newly created inventory headers by saving the same store as the first movement. Existing headers are not changed.
- Store the source product and current source price on inventory movements.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/models/ab_inventory.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/security/ir.model.access.csv
- ab_inventory/views/ab_inventory_header.xml


069d398a | hager yasser | 2026-12-08 | ab_inventory/FEAT: show pending inventory IDs and dates with newest first

Current changes before commit:

- Reserve a unique origin key for each mirrored Branch movement, using the Branch database serial and its inventory movement ID.
- Reject changes to mirrored movements and reject a retry if the same origin key contains a different quantity, store, batch, or source type.
- Keep reporting references separate from movement identity. Existing Central movements and pending workflows are unchanged.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory.py

05fd6f34 | demo-erp19 | 2026-12-10 | Receive Branch sales, stock, and cashier records independently

Current changes before commit:

- Store inventory movement quantities with six decimal places on this deployment.
- Keep existing whole-piece movements and preserve fractional quantities in the balance, period summary, and period movement reports.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/models/ab_inventory.py
- ab_inventory/changelog.d
- ab_inventory/report/ab_inventory_balance_report.py
- ab_inventory/report/ab_inventory_period_report.py

39ab434a | erp19 | 2026-12-24 | ab_inventory/ UPD , accept uom 0.51 and 5.33 and 2.34 ..etc

- Support fractional purchase package quantities when posting inventory.

Files changed: `changelog.d`, `i18n/ar.po`, `i18n/ar_001.po`, `models/ab_inventory_process.py`, `models/ab_product_source_inherit.py`, `views/ab_product_source_inherit.xml`.

Current changes before commit:

- Keep movements for legacy batches without a recorded unit conversion readable by using their reference instead of calculating an unavailable price in the display label. No stock or pricing data changes.

Files changed: `__manifest__.py`, `changelog.d`, `models/ab_inventory.py`.

f0b80544 | demo-erp19 | 2026-12-26 | ab_inventory: keep legacy movement labels readable

- Kept legacy stock movement labels readable when recorded unit conversions are unavailable.

Current changes before commit:

- Add the required odoo-javascript marker to 26 existing Arabic entries for the shared Pending Stock screen, receipt buttons, headings, empty states, and notifications in both language catalogs.
- Preserve all existing message IDs and Arabic values. Copy the three already-translated ar_001 entries missing from ar (Inventory, Operation not supported, and Save), bringing both catalogs to 99 entries. No application code, posting behavior, permissions, or schema definitions change.

Files changed:

- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/changelog.d

Verification:

- Exported current Inventory POT references from Odoo before editing. Both catalogs pass msgfmt --check-format.
- Odoo's actual code-translation reader exposed zero Inventory browser messages before the repair and all 26 afterward, for ar and ar_001.
- The authenticated test server's /web/webclient/translations endpoint returns all 26 messages for ar_001, including Pending Stock, Confirm Receipt, Receive, Refresh, store selection and loading errors. Evidence: /tmp/purchase-pending-audit/stock/web-translation-results.json.
- A running server must reload its cached code translations; updating Git alone does not refresh an existing Odoo process.


ee10a608ef2d83fdffee47b0e87d22e0cdbb7808 | hager yasser | 2026-12-28 | - fix(ab_inventory): load Arabic translations for pending stock controls

- Load the existing Arabic Pending Stock browser messages using the required JavaScript translation markers.

Files changed: `ab_inventory/changelog.d`, `ab_inventory/i18n/ar.po`, `ab_inventory/i18n/ar_001.po`.

Current changes before commit:

- Show existing creator, creation time, last editor and update time on movement lists and forms.
- Add a movement Pivot using the existing smallest-unit quantity, grouped by product, store and status.
- Add incoming/outgoing, pending-stage, creator and update-date filters, plus product, batch, status, operation and audit grouping.
- Label the existing source field Batch / Source; its existing numeric batch search remains available.
- Add the approved read-only, non-stored product_code and batch_id related fields. Show product code, product, store and numeric batch ID first in movement lists, expose both fields on forms and in search, and retain the source link as an optional list column.
- Add the approved non-stored sales_uom_id, qty_in_sales_unit and sales_qty_state display fields. Show quantities in the product default sales unit on movement lists and forms, retain physical quantities as an optional list column, and keep the Pivot explicitly in smallest units.
- Validate recorded batch ratios before converting; show an unavailable state rather than a misleading quantity when unit configuration or recorded conversion is missing or inconsistent. Preserve source-document quantity displays and all stock posting values.
- Set the model order to id descending, consistent with the movement list's existing default order.
- Maintain Arabic labels in both catalogs and increment the module version to 19.0.1.2.2.

Verification:

- Targeted upgrades succeed in the fresh isolated Sales/Inventory database.
- Normal Administrator can render movement list, form, search and Pivot in English and Arabic; all predefined domains and groups execute.
- Numeric batch search, descending model order and saved/pending aggregates pass. Before/after comparison confirms original movement quantities, states and audit timestamps are unchanged.
- Both Arabic catalogs pass msgfmt --check-format.
- Verify signed, zero and fractional sales-unit quantities, changing the default unit, missing/archived units and inconsistent batch ratios. Normal Administrator renders sales-unit quantities and explicit unavailability in English and Arabic. SQL columns and original stock movements remain unchanged.
- Verify both related values and interactive product-code/batch-number searches as normal Administrator in English and Arabic. A SQL-column comparison confirms that the inventory table schema is unchanged. A temporary product-code change reflects immediately and is rolled back in the isolated test database.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory.py
- ab_inventory/views/ab_inventory_movements.xml
