c72233228 | emadco88 | 2026-12-16 | ab_transfer/ UPD add dashboard

- Added the store-scoped Transfer Dashboard and its New Transfer shortcut.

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

Current changes before commit:

- Preselect the dashboard store on new transfers and allow switching to another authorized source before adding lines.
- Keep the store fixed when opening an existing outgoing transfer or launching from Sales POS.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-26-dashboard-transfer-origin.md
- ab_transfer/static/src/transfer_dashboard.js
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
