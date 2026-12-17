f1f3a446 | Hossam Elsheikh | 2026-12-16 | ab_transfer_requests: Add the POS request cart and supplier inbox

- Open the Transfer POS with the destination and quantities from a stock request.

Files changed:

- ab_transfer_requests/models/transfer.py

Current changes before commit:

- Preserve the stock move reason selected in Transfer POS when saving a draft started from a stock request.

Files changed:

- ab_transfer_requests/changelog.d/2026-12-17-pass-stock-move-reason.md
- ab_transfer_requests/models/transfer.py
