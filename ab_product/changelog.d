Current changes before commit:

- Use external reference terminology in labels or validation messages, with both Arabic locales supported.

Files changed:
- ab_product/changelog.d
- ab_product/i18n/ar.po
- ab_product/i18n/ar_001.po
- ab_product/models/ab_product_barcode.py
- ab_product/models/eplus_product_inherit.py

13facca07 | hossam elsheikh | 2026-11-08 | refactor(ab_product): replace legacy UoM models with product units

- refactor(ab_product): replace legacy UoM models with product units.

Files changed:
- ab_product/__manifest__.py
- ab_product/changelog.d
- ab_product/data/uom_type.xml
- ab_product/i18n/ar.po
- ab_product/i18n/ar_001.po
- ab_product/models/__init__.py
- ab_product/models/ab_product.py
- ab_product/models/ab_product_card.py
- ab_product/models/ab_product_template.py
- ab_product/models/ab_product_uom.py
- ab_product/models/ab_uom.py
- ab_product/models/eplus_product_inherit.py
- ab_product/security/ir.model.access.csv
- ab_product/views/ab_product.xml
- ab_product/views/ab_product_card.xml
- ab_product/views/ab_uom.xml

commit 3db5d596c9429ff082c3fe9b0466692b945f788f
Author: emadco88 <emadco88@gmail.com>
Date:   2026-07-28T15:21:42+03:00

    INIT commit pos19

- INIT commit pos19.

Files changed:

- ab_product/__init__.py
- ab_product/__manifest__.py
- ab_product/data/origin.xml
- ab_product/data/uom_type.xml
- ab_product/data/usage_causes.xml
- ab_product/data/usage_manner.xml
- ab_product/models/__init__.py
- ab_product/models/ab_product.py
- ab_product/models/ab_product_barcode.py
- ab_product/models/ab_product_barcode_temp.py
- ab_product/models/ab_product_card.py
- ab_product/models/ab_product_company.py
- ab_product/models/ab_product_group.py
- ab_product/models/ab_product_management_field_rule.py
- ab_product/models/ab_product_origin.py
