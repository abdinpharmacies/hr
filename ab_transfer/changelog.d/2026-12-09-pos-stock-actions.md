71a7dc49 | emadco88 | 2026-12-08 | ab_transfer/FIX: confirm purchase posting before showing stock received

Current changes before commit:

- Place Pending Stock and Transfer POS beside Sold Without Stock in the Sales POS header. Use matching compact buttons and keep the pending receipt count and existing launch actions.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-09-pos-stock-actions.md
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_window.xml

Verification on a disposable Odoo 19 database covered the module upgrade, both launch actions, centered English and Arabic layouts and narrow-window spacing.
