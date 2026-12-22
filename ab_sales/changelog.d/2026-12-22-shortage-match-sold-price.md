7a956720 | hager yasser | 2026-12-22 | ab_sales/FIX: make Enter activate Distribute in POS

- Enter activates Distribute in the POS stock distribution dialog.

Files changed:
- ab_sales/changelog.d/2026-12-22-distribution-enter-shortcut.md
- ab_sales/static/src/pos/stock_distribution.js
- ab_sales/static/src/pos/stock_distribution.xml

Current changes before commit:

- Reconcile Sold Without Stock against verified, unexpired stock at the original sold price across expiry dates, without changing the bill's payment state or normal POS allocation.
- Explain price-based reconciliation in the warning, Arabic translations, and Branch POS guide.

Files changed:
- ab_sales/changelog.d/2026-12-22-shortage-match-sold-price.md
- ab_sales/doc/branch_pos_shortage.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
