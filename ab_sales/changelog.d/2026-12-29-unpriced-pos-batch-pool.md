## f983fe114c03f3d8113adb65ef48e9f711927e67 - emadco88 - 2026-12-29

Original commit subject: ab_sales/ UPD explicit error message

User-facing changes:
- Improve POS stock validation messages with product context.

Files changed:
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js

## Current changes before commit:

User-facing changes:
- Show one All batches option for products with the Priced flag disabled, combining eligible stock across batch prices and expiry dates within the selected store.
- Keep the existing highest-stocked-or-catalog selling price and normalize compatible batch selling units to the product default unit in badges, product balances and refreshed stock details.
- Preserve separate batches when their unit categories are incompatible and exclude expired or out-of-store stock.
- Allocate pooled invoice lines across original batches and preserve their physical quantities and revision checks for reconciliation and returns.
- Reconcile existing mixed-price reservations without deducting twice, and accept genuine shortages using the same normalized unit basis.
- Refresh cached per-batch drafts into the merged option while preserving physical demand and invoice value.
- Add the All batches label to the POS badge and distribution dialog in English and both Arabic catalogs; increment Sales to 19.0.5.1.25.

Verification:
- Upgrade Product Source and Sales successfully in isolated codex_pos_unpriced_pool_20261229, then upgrade Sales after loading both Arabic catalogs.
- Pass 31 Odoo checks covering allocation, price and group tampering, unit conversion, store/expiry isolation, public access denial, full local sale posting, shortage reconciliation and prevention of duplicate deductions. Fixtures are rolled back.
- Pass 11 executable checks against production POS methods and distribution functions, including restored drafts and unit changes.
- Load the real POS window in Chromium without JavaScript errors. Interactive sale entry beyond the employee PIN screen was not performed.
- Validate Python/XML, JavaScript syntax, both PO catalogs and whitespace. Stop the temporary localhost-only Odoo server after browser verification.

Files changed:
- ab_sales/STOCK_LEDGER.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-29-unpriced-pos-batch-pool.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/stock_distribution.js
- ab_sales/static/src/pos/stock_distribution.xml
