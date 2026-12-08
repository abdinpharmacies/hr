17132ff1 | Hossam Elsheikh | 2026-12-08 | ab_sales/FEAT: process branch purchase receipt rejections on Central

Current changes before commit:

- Return declined purchase lines to Pending Main. A new release requires a fresh decision and keeps the previous reason and posted journal intact.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-purchase-receipt-correction.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/purchase.py
- ab_sales/models/receiver.py
