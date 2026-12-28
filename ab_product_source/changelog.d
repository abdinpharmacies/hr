Current changes before commit:

- Search by exact batch ID in all product-source selectors, including Search More.
- Put exact ID matches first without removing code or barcode matches. Display the batch ID in brackets after the product name.

Files changed:

- ab_product_source/changelog.d
- ab_product_source/models/ab_product_source.py

5b96497d1 | hossam elsheikh | 2026-11-08 | refactor(ab_product_source): align source units with product UoM

- Convert source prices and costs through canonical product UoM factors.

Files changed:

- ab_product_source/changelog.d
- ab_product_source/models/ab_product_source.py

commit 4786f546e25101fcf835b0d15e032b177343258e
Author: emadco88 <emadco88@gmail.com>
Date:   2026-09-23T16:34:25+03:00

    ab_product_source/ FIX Odoo 19 manifest metadata

- Standardize the Odoo 19 manifest metadata while preserving dependencies and data-file order.

Files changed:

- ab_product_source/__manifest__.py
- ab_product_source/changelog.d

commit 3600e7503ecc50ab89eb8b48ead075cb9d3287fc
Author: emadco88 <emadco88@gmail.com>
Date:   2026-09-23T15:56:48+03:00

    ab_product_source/ NEED FIX , STILL ODOO15

- Import the existing Odoo 15 module as a foundation; full Odoo 19 compatibility remains pending.

Files changed:

- ab_product_source/__init__.py
- ab_product_source/__manifest__.py
- ab_product_source/models/__init__.py
- ab_product_source/models/ab_product_source.py
- ab_product_source/security/ir.model.access.csv
- ab_product_source/static/description/icon.png
- ab_product_source/views/ab_product_source.xml
- ab_product_source/views/menus.xml
- ab_product_source/views/sql_source_id.txt

Reference commit: `92f01326` — emadco88 — 2026-12-26
Subject: Search Branch product sources by exact batch ID

Current changes before commit:

- Record the default sales unit and its category on each new batch without changing its recorded stock unit.

Files changed:

- `ab_product_source/changelog.d`
- `ab_product_source/i18n/ar.po`
- `ab_product_source/i18n/ar_001.po`
- `ab_product_source/models/ab_product_source.py`
