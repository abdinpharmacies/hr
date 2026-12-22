7a956720 | hager yasser | 2026-12-22 | ab_sales/FIX: make Enter activate Distribute in POS

- Enter activates Distribute in the POS stock distribution dialog.

Files changed:
- ab_sales/changelog.d/2026-12-22-distribution-enter-shortcut.md
- ab_sales/static/src/pos/stock_distribution.js
- ab_sales/static/src/pos/stock_distribution.xml

Current changes before commit:

- Go directly to the normal submit confirmation when the branch verifies that a product has no sellable stock. Keep the original draft lines, prices, quantities, and shortage reasons.
- Keep stock distribution review for partial shortages and when opened explicitly with F8. The branch still validates shortage reasons and stock availability on submission.

Files changed:
- ab_sales/changelog.d/2026-12-22-pos-skip-zero-stock-distribution.md
- ab_sales/static/src/pos/pos_action.js
