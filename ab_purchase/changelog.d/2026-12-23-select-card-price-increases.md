874628f4 | demo-erp19 | 2026-12-17 | ab_purchase/FEAT: confirm item-card price updates after saving invoices

- Added the purchase form confirmation for item-card price changes.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-17-card-price-confirmation.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/__init__.py
- ab_purchase/models/price_confirmation.py
- ab_purchase/static/src/price_confirmation.js
- ab_purchase/static/src/price_confirmation.xml
- ab_purchase/views/ab_purchase_header.xml

Current changes before commit:

- Show an item-card price prompt only when an invoice proposes a price increase at the card's displayed precision.
- Let users select individual items and apply only their selected increases. Start each prompt with every item unchecked and ask for review again when the preview changes.
- Provide Arabic labels for the selection column and dialog buttons.
- Let Purchase Data Entry users apply selected, verified increases through the invoice popup when they lack direct product-card write access.

Files changed:

- ab_purchase/changelog.d/2026-12-23-select-card-price-increases.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/price_confirmation.py
- ab_purchase/static/src/price_confirmation.js
- ab_purchase/static/src/price_confirmation.xml

Verification:

- Verified the live preview for higher, lower and equal prices. Intercepted product writes to verify selected-only application and stale confirmation handling.
- Verified the selection, cancellation and stale refresh in the purchase form controller. Odoo bundled the dialog JavaScript and XML, and loaded the new labels in both Arabic catalogs.
- Verified the scoped price write with a Data Entry account and confirmed denial for an account without invoice write access. Intercepted the write to preserve live prices.
