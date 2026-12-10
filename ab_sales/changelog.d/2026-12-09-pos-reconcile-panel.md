551d5911 | Hossam Elsheikh | 2026-12-09 | ab_sales: improve POS shortage reconciliation and hide External Reference by default

Current changes before commit:

- Show the POS shortage panel and the store's waiting-bill count for authorized employees, even at zero or when stock is unavailable.
- Keep stores that cannot reconcile stock read-only; existing rules for deducting stock are unchanged.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-09-pos-reconcile-panel.md
- ab_sales/doc/branch_pos_shortage.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/shortage_reconciliation.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/shortage_reconciliation.js
- ab_sales/static/src/pos/shortage_reconciliation.xml
