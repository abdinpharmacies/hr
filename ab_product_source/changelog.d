Current changes before commit:

- Search by exact batch ID in all product-source selectors, including Search More.
- Put exact ID matches first without removing code or barcode matches. Display the batch ID in brackets after the product name.

Files changed:

- ab_product_source/changelog.d
- ab_product_source/models/ab_product_source.py

2f5db4b42 | erp19 | 2026-12-25 | ab_product_source/ UPD allow user_id=2 to update cat and uom even if product has related source records

- Allow Odoo user ID 2 to edit the product's category and default sales and purchase units after batch sources exist; retain the source lock for other users and for legacy unit fields.
- Select an active sales unit when the product category changes, clear any incompatible purchase default, and reject invalid default units in the ORM.
- Limit the unit selectors to active units in the chosen category on both product forms.

Files changed:

- ab_product_source/changelog.d
- ab_product_source/i18n/ar.po
- ab_product_source/i18n/ar_001.po
- ab_product_source/models/ab_product_inherit.py
- ab_product_source/views/ab_product_inherit.xml

1364b3bc | erp19 | 2026-12-24 | ab_inventory/ UPD , accept uom 0.51 and 5.33 and 2.34 ..etc

- Interpret approved purchase fraction ranges using the recorded batch ratios, including whole units plus a fraction, without changing the invoice quantity or the exact converter used by other stock flows.
- Preserve the stock quantity of already-posted purchases even if a new entry of the same fraction would be ambiguous.

Files changed:

- ab_product_source/changelog.d
- ab_product_source/models/ab_product_source.py

9e5d01fe | demo-erp19 | 2026-12-23 | Lock product units when a product source exists

- Lock a product's unit settings as soon as a product source exists, even without inventory movements. Show the lock on the Product form and the Product Card's Sub Products list, and apply it to imports and API writes.
- Translate the lock message in both Arabic languages.

Files changed:

- ab_product_source/__manifest__.py
- ab_product_source/changelog.d
- ab_product_source/i18n/ar.po
- ab_product_source/i18n/ar_001.po
- ab_product_source/models/__init__.py
- ab_product_source/models/ab_product_inherit.py
- ab_product_source/views/ab_product_inherit.xml

Verification:

- Installed and upgraded in a disposable Odoo 19 database without Inventory. Verified read-only views, blocked direct and multi-product UoM changes, normal edits to unrelated fields, and the `ar_001` message.

43af8349 | emadco88 | 2026-11-09 | migrate19 INIT

- Introduced product sources on the migration branch.

e836d962 | Hossam Elsheikh | 2026-12-01 | ab_product_source: Recompute unit cost when price, discount or tax changes

- Updated purchase cost calculations.

Files changed:

- ab_product_source/models/ab_product_source.py

fc77c44c | hossam elsheikh | 2026-12-01 | ab_product_source: Snapshot unit conversions on stock batches

- Record the document unit label and conversion on each batch. Use the recorded factors for historical quantities, prices and costs.

Files changed:

- ab_product_source/changelog.d
- ab_product_source/i18n/ar.po
- ab_product_source/i18n/ar_001.po
- ab_product_source/models/ab_product_source.py
- ab_product_source/views/ab_product_source.xml

Reference commit: `65676123` — emadco88 — 2026-12-26
Subject: Search Central product sources by exact batch ID

Current changes before commit:

- Record the default sales unit and its category on each new batch without changing its recorded stock unit.

Files changed:

- `ab_product_source/changelog.d`
- `ab_product_source/i18n/ar.po`
- `ab_product_source/i18n/ar_001.po`
- `ab_product_source/models/ab_product_source.py`
