79dbcc0f | erp19 | 2026-11-27 | ab_purchase/ FIX translation

- Updated Arabic purchase translations.

Current changes before commit:

- Select purchase invoice units from the product category and use the configured purchase default or sales default.
- Preserve pricing per selected unit, submitted documents and the units shown on returns. Validate physical quantities against the stock unit before posting.

Files changed:

- ab_purchase/models/__init__.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_line.xml
- ab_purchase/views/ab_purchase_notice_header.xml
- ab_purchase/views/ab_purchase_notice_line.xml
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/changelog.d/2026-11-30-product-units.md
