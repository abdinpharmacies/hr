# ab_sales

b696b8c8 | hossam elsheikh | 2026-11-08 | refactor(ab_sales): remove branch inventory dependency

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-11-05-canonical-product-uom.md
- ab_sales/changelog.d/2026-11-08-branch-inventory-removal.md
- ab_sales/models/ab_sales_line.py


Current changes before commit:

- Provide the Purchase Receiver privilege for live POS approvals. Retire the local receipt list, form, header and line models.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/security/purchase_receipts.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-11-29-purchase-receipt.md
