Current changes before commit:

- Skip products with a source line when the automatic unit setup runs, so it respects the unit lock without blocking setup for other products.

Files changed:

- ab_product/changelog.d
- ab_product/models/ab_product.py

5c16d5a7 | demo-erp19 | 2026-12-23 | ab_product: Generate sequential product codes by name prefix

- Assign new products a Latin name prefix and a separate serial per prefix. Use PRD when the name has no Latin letters.
- Allocate codes through Odoo sequences, accounting for existing and archived codes. Preserve existing codes and codes supplied by integrations.
- Assign duplicate products a new code on the same product card. Offer automatic codes when saving a product from either creation screen.

Files changed:

- ab_product/__manifest__.py
- ab_product/changelog.d
- ab_product/data/product_code_sequence.xml
- ab_product/models/ab_product.py
- ab_product/views/ab_product.xml
- ab_product/views/ab_product_card.xml

Verification:

- Installed ab_product in a disposable database on Central's Odoo 19 server.
- Verified standalone and nested creation, per-prefix numbering, Latin normalization, fallback, archived codes, serials over 999, explicit codes, copying and code lookup.
- Two simultaneous first uses of the QZX prefix committed distinct codes with a single prefix sequence.

8aa86eeb | Hossam Elsheikh | 2026-12-17 | ab_product: Fix product form creation and automatic unit tags

- Allow authorized product editors to create products from the standalone product form and generate unit tags when saving a unit category.

Files changed:

- ab_product/changelog.d
- ab_product/models/ab_product.py

d15b882f | emadco88 | 2026-12-06 | ab_product: clarify external references on products, cards, and barcodes

- Clarify external system references in the addon’s user-facing terminology. Includes Arabic translations.

Files changed:
- ab_product/changelog.d
- ab_product/i18n/ar.po
- ab_product/i18n/ar_001.po
- ab_product/models/ab_product_barcode.py
- ab_product/models/eplus_product_inherit.py

0c990f02e | emadco88 | 2026-12-05 | ab_product/ UPD Fix duplicate UoM access IDs and restrict unit maintenance to administrators

- ab_product/ UPD Fix duplicate UoM access IDs and restrict unit maintenance to administrators.

Files changed:
- ab_product/changelog.d
- ab_product/security/ir.model.access.csv

Earlier development notes:

- Fix duplicate unit-of-measure access XML IDs found during clean installation; reserve maintenance for Settings users.

Files changed:
- ab_product/changelog.d
- ab_product/security/ir.model.access.csv

Recent commit: 8f154f6e8 | hossam elsheikh | 2026-12-01 | ab_product: Replace legacy ab_uom with ab_product_uom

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

6c127b5a | Hossam Elsheikh | 2026-12-01 | ab_product: Add shared quantity parsing and medicine pricing defaults

- Maintained product quantities and default pricing.

Files changed:

- ab_product/i18n/ar.po
- ab_product/i18n/ar_001.po
- ab_product/models/__init__.py

Current changes before commit:

- Use the product category for the sales, purchase and stock unit choices. Preserve configured packaging when importing catalogue data.

Files changed:

- ab_product/__manifest__.py
- ab_product/data/uom_type.xml
- ab_product/i18n/ar.po
- ab_product/i18n/ar_001.po
- ab_product/models/__init__.py
- ab_product/models/ab_product.py
- ab_product/models/ab_product_card.py
- ab_product/models/ab_product_template.py
- ab_product/models/ab_uom.py
- ab_product/models/eplus_product_inherit.py
- ab_product/security/ir.model.access.csv
- ab_product/views/ab_product_card.xml
- ab_product/views/ab_uom.xml

Central deployment:

- The targeted ab_product upgrade succeeded. Verified lookup by exact code under an ordinary Purchase Data Entry account.
- Removed the disposable validation database after testing. No test products were created in the live catalog.
