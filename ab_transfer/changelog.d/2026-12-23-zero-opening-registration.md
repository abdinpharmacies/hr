a7042f6e5 | hager yasser | 2026-12-23 | ab_transfer/FIX: restore compact Print PDF button in transfer screens

- Restored printing the stock transfer slip from transfer details.

Files changed: `README.md`, `__manifest__.py`, `changelog.d/2026-12-23-transfer-print-restore.md`, `static/src/transfer_slip.js`, `static/src/transfer_window.js`, `static/src/transfer_window.xml`.

Current changes before commit:

- Show zero-quantity opening batch registrations separately in Pending Stock and use the existing receiver authorization and retry queue.
- Save the registered Central batch locally at zero only after acknowledgement, making it eligible for historical returns without adding sellable stock.
- The targeted Branch upgrade passed. Rollback-only checks verified Arabic, store scope, exact zero, retry after a lost acknowledgement, and one stock credit from a physical historical return.

Files changed: `changelog.d/2026-12-23-zero-opening-registration.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/pending_stock_display.py`, `models/standalone_receipt.py`, `models/workflow.py`, `static/src/pending_stock.js`.
