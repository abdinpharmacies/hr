eeaef49c | demo-erp19 | 2026-12-15 | ab_transfer/ FEAT Receive Branch returns into pending_mai

- Receive stock returned from a Branch into the Central receipt workflow.

Files changed:

- ab_transfer/models/workflow.py

Current changes before commit:

- Record the optional stock move reason on both Central headers and include it in the receipt data sent to Branch.
- Display the reason on the Central transfer and inventory forms in the user's language.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-stock-move-reason.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/document.py
- ab_transfer/models/inventory.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/stock_move_reason.js
- ab_transfer/views/transfer.xml
