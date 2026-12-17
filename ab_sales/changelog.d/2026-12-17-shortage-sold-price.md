ad13b3bb | emadco88 | 2026-12-17 | ab_sales/FIX: align POS shortcut bar beside sidebar and trim hints

- Keep POS shortcuts beside the sidebar and trim visible hints.

Files changed:

- ab_sales/changelog.d/2026-12-17-pos-shortcut-layout.md
- ab_sales/static/src/pos/pos_action.scss
- ab_sales/static/src/pos/pos_action.xml

Current changes before commit:

- Add Sold price between Product and Sold in the Sold Without Stock dialog.
- Return each original sale line's stored sell_price as sold_price; display two localized decimal places and preserve zero prices and separate lines for distinct sale prices.
- Add سعر البيع to both Arabic catalogs using the exported Odoo POT. Increase ab_sales to 19.0.5.1.22.
- Preserve stock quantities, payment states, store permissions and reconciliation actions. No schema, dependency, hook or security configuration changes.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-17-shortage-sold-price.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/shortage_reconciliation.py
- ab_sales/static/src/pos/shortage_reconciliation.js
- ab_sales/static/src/pos/shortage_reconciliation.xml

Verification:

- Targeted ab_sales upgrade succeeds on existing abdin_replica19 using ports 5069/5072, workers=0 and max-cron-threads=0.
- Database-enforced read-only checks verify the existing shortage bill 217179 (H-FORMULA CREAM, sold price 13.00), preserved quantities/unit/payment state, and denial without an employee POS session.
- In-memory serializer fixtures verify zero and distinct sold prices for the same product without catalog-price fallback. No test database or saved test records; no bill reconciliation executed.
- Both Arabic catalogs pass msgfmt --check-format and runtime translation checks for ar/ar_001. Python/manifest/XML syntax and diff whitespace checks pass.
- Test scripts/results remain outside the addon under /tmp/branch19-sold-price-*. Original source backup: /tmp/branch19-sold-price-original.tar.
- Formatter tests use Odoo's actual number-formatting helpers and pass for zero, integer, fractional, rounding and localized decimal values. Compiled backend assets include the sold-price template and binding.
- Activate with the existing odoo19.service; refresh the browser to load the updated POS assets. Changes remain uncommitted.
