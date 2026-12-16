a2b26b67 | demo-erp19 | 2026-12-16 | ab_transfer: authorize Branch stock rejections on Central

- Added rejection with reasons for transfers and reservation releases.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-stock-reject.md
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py

Current changes before commit:

- Deduct verified sender stock when dispatch is confirmed.
- Replace the dedicated return workflow with one linked Pending Stock receipt at the original sender.
- Keep the original cancelled destination credit in history without posting sellable stock.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-linked-transfer-return.md
- ab_transfer/models/document.py
- ab_transfer/models/workflow.py
- ab_transfer/views/transfer.xml
