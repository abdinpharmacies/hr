# ab_purchase

7452b91a | hossam elsheikh | 2026-12-01 | ab_purchase: Use product UoMs on invoices and preserve historical return units

- Purchase invoices use the product's units and returns retain the original batch conversion.

Files changed:

- ab_purchase/changelog.d/2026-12-01-unified-units.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/views/ab_purchase_header.xml

Current changes before commit:

- Identify an invalid product conversion when selecting a purchase unit or saving a new invoice line.
- Allow manual pricing when the previous purchase lacks a usable conversion and guard draft unit changes that rely on recorded prices.

Files changed:

- ab_purchase/changelog.d/2026-12-02-historical-price-conversion.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/purchase_unit.py
