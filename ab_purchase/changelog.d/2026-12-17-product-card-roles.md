874628f4 | demo-erp19 | 2026-12-17 | ab_purchase/FEAT: confirm item-card price updates after saving invoices

- Ask users to confirm item-card price updates when a saved purchase invoice contains a price change.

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

- Add Product Card Manager with read, create, and edit access to products and their shared cards.
- Add Data Entry Manager with the existing Data Entry workflow and Product Card Manager permissions.
- Give both roles access to the Products menu under Purchase.

Files changed:

- ab_purchase/changelog.d/2026-12-17-product-card-roles.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/security/ir.model.access.csv
- ab_purchase/security/security_groups.xml
- ab_purchase/views/menus.xml
