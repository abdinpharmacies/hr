ed8da3f6 | Hossam Elsheikh | 2026-12-17 | ab_purchase: Add Product Card Manager and Data Entry Manager roles

- Give the new manager roles access to product cards and the Products menu.

Files changed:

- ab_purchase/changelog.d/2026-12-17-product-card-roles.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/security/ir.model.access.csv
- ab_purchase/security/security_groups.xml
- ab_purchase/views/menus.xml

Current changes before commit:

- Skip unusable recorded conversions before selecting the newest purchase from the same supplier, then from any supplier. Use that line's converted prices and taxes, including zero prices.
- When no history qualifies, convert the product's default selling price and cost from its sales unit to the purchase unit. Clear previous taxes and prompt for missing prices in English or Arabic.
- Keep unit validation on existing lines and leave historical stock and purchase records unchanged.

Files changed:

- ab_purchase/changelog.d/2026-12-21-purchase-price-autofill.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py

Verification:

- Installed and upgraded ab_purchase on an isolated Odoo 19 database. Reproduced the original warning with a missing factor before the fix.
- Rollback checks passed for unsaved invoices, supplier priority, invalid factors, box and strip conversion, taxes, manual edits, missing defaults, zero prices, public access denial and Arabic localization.
- Both catalogs passed msgfmt --check-format. Test results and upgrade logs are in /tmp/ab_purchase_autofill_tosI87vY.
