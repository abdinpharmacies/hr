Commit: 56cfccd4
Author: emadco88
Date: 2026-12-19
Subject: REFACTOR use json_metadata and json_message compatible with central api

- Keep transfer events compatible with the shared Central sync envelope.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/changelog.d/2026-12-19-branch-sync-v2.md

Current changes before commit:

- Print complete transfer slips with document number, date, both stores, products, batches, quantities, units, and signature spaces.
- Use verified batch conversion and explicit piece quantities without changing inventory or receipt state.
- Maintain Arabic and English report labels and print actions in both Arabic catalogs.
- Add scoped print buttons to outgoing/history and incoming transfer details, including POS employee sessions.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/README.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/printing.py
- ab_transfer/report/transfer_slip.xml
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
- ab_transfer/static/src/transfer_slip.js
- ab_transfer/changelog.d/2026-12-21-transfer-slip-printing.md

Validation:

- Clean module installation and targeted upgrade passed on isolated Odoo 19 databases.
- English and Arabic PDFs passed, including 71 lines across three pages.
- Verified unit conversion, missing-value column alignment, unauthorized access rejection, and unchanged inventory/status.
- Checked both Arabic catalogs with msgfmt --check-format.
