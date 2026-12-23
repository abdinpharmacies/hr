7d4ac2e0 | Hossam Elsheikh | 2026-12-22 | ab_purchase/Automatically fill selling and purchase prices using valid purchase history, without interrupting purchase entry when an older record has missing conversion information.

- Fill prices from purchase history with valid unit conversions.

Files changed:

- ab_purchase/changelog.d/2026-12-21-purchase-price-autofill.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py

Current changes before commit:

- Add Price Discount (%) to draft invoice lines. Use Price as the base and recalculate Purchase Price, taxes, and totals using the existing price fields.
- Derive the displayed percentage from the prices without storing it in a new column. Accept discounts from 0 to 100 percent.
- Include the discount in draft line keyboard navigation and translate its label, help, and validation in both Arabic catalogs.

Files changed:

- ab_purchase/changelog.d/2026-12-23-price-discount.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/static/src/draft_line_navigation.js
- ab_purchase/views/ab_purchase_header.xml

Verification:

- Upgraded ab_purchase on Central. Verified draft onchange totals, validation limits, and a Data Entry save through the invoice form model in a rolled-back transaction.
- Verified the deployed English and Arabic labels, checked both catalogs, and confirmed the field adds no database column.
