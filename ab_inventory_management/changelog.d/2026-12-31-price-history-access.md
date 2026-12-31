01476d3d | demo-erp19 | 2026-12-29 13:01:08 +0000 | ab_inventory_management/improve the ui and using json field to build the product price update audit in purchase reports

- Added purchase invoice price history with date filters, grouping, and invoice and batch links.
- Restricted history to Purchase Managers and kept price changes out of ordinary batch reads and exports.

Files changed:

- ab_inventory_management/__manifest__.py
- ab_inventory_management/changelog.d/2026-12-29-correction-selection.md
- ab_inventory_management/changelog.d/2026-12-29-purchase-price-history.md
- ab_inventory_management/i18n/ar.po
- ab_inventory_management/i18n/ar_001.po
- ab_inventory_management/models/__init__.py
- ab_inventory_management/models/price_history.py
- ab_inventory_management/models/recount.py
- ab_inventory_management/models/submission.py
- ab_inventory_management/static/src/correction_form.js
- ab_inventory_management/static/src/correction_form.xml
- ab_inventory_management/static/src/price_history.js
- ab_inventory_management/static/src/price_history.xml
- ab_inventory_management/views/correction.xml
- ab_inventory_management/views/price_history.xml

Current changes before commit:

- Allow Purchase Data Entry and inherited roles to open Purchase → Reports → Product Price Updates alongside Purchase Managers.
- Keep invoice and batch visibility rules and all price editing permissions unchanged.
- Explain the required roles in English and Arabic when access is denied.

Files changed:

- ab_inventory_management/__manifest__.py
- ab_inventory_management/changelog.d/2026-12-31-price-history-access.md
- ab_inventory_management/i18n/ar.po
- ab_inventory_management/i18n/ar_001.po
- ab_inventory_management/models/price_history.py
- ab_inventory_management/views/price_history.xml
