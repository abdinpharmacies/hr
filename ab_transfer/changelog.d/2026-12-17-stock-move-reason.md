8e7f56e4 | emadco88 | 2026-12-16 | ab_transfer: receive rejected stock through Branch Pending Stock

- Manage rejected stock receipts through Branch Pending Stock.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/static/src/transfer_window.js

Current changes before commit:

- Ask for a stock move reason in the Transfer POS before saving or submitting an ordinary transfer. Show the same choice when submitting an older draft with a blank reason.
- Store the reason on both headers, pass it through dispatch and receipt, and preserve the original dispatch data on retry.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-stock-move-reason.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/document.py
- ab_transfer/models/inventory.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/stock_move_reason.js
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
- ab_transfer/views/transfer.xml
