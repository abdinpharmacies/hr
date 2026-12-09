ba261af4 | emadco88 | 2026-12-08 | ab_sales/ UPD authorize PIN sales and reconcile Branch stock shortages

Current changes before commit:

- Open Sold Without Stock from the active employee's store, including when no draft is selected. The existing reconciliation permission and Branch stock ownership checks apply.
- Find bills by number, product name or code. Review payment status, shortage reasons and the remaining quantities in sale units before reconciling.
- Keep stock actions together in the POS header on wide and narrow windows. Support English and Arabic in the popup.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-09-pos-stock-reconciliation.md
- ab_sales/doc/branch_pos_shortage.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/shortage_reconciliation.py
- ab_sales/static/src/pos/pos_action.scss
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/shortage_reconciliation.js
- ab_sales/static/src/pos/shortage_reconciliation.xml

Verification on a disposable Odoo 19 database covered the module upgrade, employee and store access checks, a 21-bill queue, a mixed bill and a partially reserved paid bill. Reconciliation reserved only the outstanding pieces and preserved the payment. Chrome exercised search, reconciliation, empty results and insufficient-stock feedback in the POS.
