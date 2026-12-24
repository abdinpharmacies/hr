Current changes before commit:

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
