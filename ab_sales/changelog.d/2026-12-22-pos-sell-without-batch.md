7a956720 | hager yasser | 2026-12-22 | ab_sales/FIX: make Enter activate Distribute in POS

- Enter activates Distribute in the POS stock distribution dialog.

Files changed:
- ab_sales/changelog.d/2026-12-22-distribution-enter-shortcut.md
- ab_sales/static/src/pos/stock_distribution.js
- ab_sales/static/src/pos/stock_distribution.xml

Current changes before commit:

- Allow the POS to confirm and submit a shortage without a stock group, including when the product has no saved batches.
- Keep group validation on stocked quantities and continue to enforce the true deficit and the shortage reason.

Files changed:
- ab_sales/changelog.d/2026-12-22-pos-sell-without-batch.md
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/stock_distribution.js
