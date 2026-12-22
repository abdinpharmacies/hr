a3382bb1 | emadco88 | 2026-12-22 | ab_sales/ FIX sold without stock and reconciliation issues

- Fixed zero-stock submission and same-price shortage reconciliation.

Files changed:
- ab_sales/changelog.d/2026-12-22-pos-sell-without-batch.md
- ab_sales/changelog.d/2026-12-22-pos-skip-zero-stock-distribution.md
- ab_sales/changelog.d/2026-12-22-shortage-match-sold-price.md
- ab_sales/doc/branch_pos_shortage.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/stock_distribution.js

Current changes before commit:

- Open Sales Return and Historical Return dialogs at 90% of the viewport on desktop without changing other dialogs or the mobile layout.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-22-wide-return-window.md
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.scss
