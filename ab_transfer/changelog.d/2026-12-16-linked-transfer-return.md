6b1110f2 | emadco88 | 2026-12-16 | ab_transfer: add Reject to Branch Pending Stock

- Added rejection with reasons for transfers and reservation releases.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-stock-reject.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Deduct verified sender stock when dispatch is confirmed.
- Replace the dedicated return workflow with one linked Pending Stock receipt at the original sender.
- Keep the original cancelled destination credit in history without posting sellable stock.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-linked-transfer-return.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/document.py
- ab_transfer/models/pending_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_dashboard.js
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
- ab_transfer/views/transfer.xml
