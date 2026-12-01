# ab_purchase

226c4c17 | Hossam Elsheikh | 2026-12-01 | ab_purchase: Use product UoMs, post stock on receipt and fix supplier balances

- Updated purchase units, branch receipts and supplier balances.

Files changed:

- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/views/ab_purchase_header.xml

Current changes before commit:

- Select the purchase unit directly from the product catalogue. Use the batch conversion for historical returns and keep supplier accounting and branch receipt approval in their existing workflows.

Files changed:

- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/views/ab_purchase_header.xml
