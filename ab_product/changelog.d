# ab_product

43af8349 | emadco88 | 2026-11-09 | migrate19 INIT

- Added the migrate product catalog, product cards and unit definitions.

Files changed:

- ab_product/__init__.py
- ab_product/__manifest__.py
- ab_product/data/cron_product_uom.xml
- ab_product/data/origin.xml
- ab_product/data/uom_type.xml
- ab_product/data/usage_causes.xml
- ab_product/data/usage_manner.xml
- ab_product/models/__init__.py
- ab_product/models/ab_product.py
- ab_product/models/ab_product_barcode.py
- ab_product/models/ab_product_card.py
- ab_product/models/ab_product_company.py
- ab_product/models/ab_product_group.py
- ab_product/models/ab_product_origin.py
- ab_product/models/ab_product_tag.py
- ab_product/models/ab_product_template.py
- ab_product/models/ab_product_uom.py
- ab_product/models/ab_scientific_group.py
- ab_product/models/ab_uom.py
- ab_product/models/ab_usage_causes.py
- ab_product/models/ab_usage_manner.py
- ab_product/models/eplus_product_inherit.py
- ab_product/security/ir.model.access.csv
- ab_product/static/description/icon.png
- ab_product/static/src/js/barcode_scan.js
- ab_product/views/ab_product.xml
- ab_product/views/ab_product_barcode.xml
- ab_product/views/ab_product_card.xml
- ab_product/views/ab_product_company.xml
- ab_product/views/ab_product_group.xml
- ab_product/views/ab_product_origin.xml
- ab_product/views/ab_product_tag.xml
- ab_product/views/ab_product_uom.xml
- ab_product/views/ab_scientific_group.xml
- ab_product/views/ab_uom.xml
- ab_product/views/ab_usage_causes.xml
- ab_product/views/ab_usage_manner.xml

Current changes before commit:

- Restore the central product pricing flag used by Sales. New medicines default to priced unless the caller explicitly sets the flag.

- Register the central quantity model used by sales and return lines to enter quantities as expressions.
- Translate its quantity labels and input help into Arabic.

Files changed:

- ab_product/changelog.d
- ab_product/i18n/ar.po
- ab_product/i18n/ar_001.po
- ab_product/models/__init__.py
- ab_product/models/ab_product_qty.py
- ab_product/models/ab_product_pricing.py
