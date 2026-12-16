572be62f | emadco88 | 2026-12-16 | ab_transfer/views/transfer.xml FIX the menu name and add web_icon

- Updated the Transfers menu and its app icon.

Files changed:

- ab_transfer/views/transfer.xml

Current changes before commit:

- Open the Transfer Dashboard first for users with transfer access.
- Show store-scoped dispatches, incoming receipts, outgoing transfers, and the operator’s saved drafts.
- Open the existing workflows from the dashboard without changing posting or permissions.
- Translate the dashboard for both supported Arabic locale codes.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-transfer-dashboard.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/pending_receipt.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_dashboard.js
- ab_transfer/static/src/transfer_dashboard.scss
- ab_transfer/static/src/transfer_dashboard.xml
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
- ab_transfer/views/transfer.xml
