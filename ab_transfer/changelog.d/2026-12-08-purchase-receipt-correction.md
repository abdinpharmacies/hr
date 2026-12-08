e2ea67f8 | Hossam Elsheikh | 2026-12-08 | ab_transfer/FEAT: reject purchase receipts with a reason from POS Pending Stock

Current changes before commit:

- Wait for the selected purchase receipt to be posted before displaying confirmation in Pending Stock.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-08-purchase-receipt-correction.md
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
