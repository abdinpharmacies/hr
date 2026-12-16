aaf7bb11 | emadco88 | 2026-12-08 | ab_sales UPD use Branch-owned stock with ordered sync and receipt batch imports

- Used the Branch ledger for local balances and saved Central balances for remote stores assigned to the replica.

Files changed:

- ab_sales/models/store_totals.py

Current changes before commit:

- Show the Central all-branch stock total on POS product cards and load totals in batches.
- Add branch search to the stock dialog and preserve the zero-stock filter.
- Translate the branch search field, its accessible label, the clear button, and the empty result message in both Arabic locales.
- Label cached balances and keep them separate from the stock used for checkout.
- Pass the active POS session and product code to the stock dialog so the transfer request addon can show its controls.

Files changed:

- ab_sales/changelog.d/2026-12-16-pos-all-branch-stock.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/store_totals.py
- ab_sales/static/src/add_products/product_card.xml
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/store_totals_dialog.js
- ab_sales/static/src/pos/store_totals_dialog.xml
