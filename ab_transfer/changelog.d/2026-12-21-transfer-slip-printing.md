Commit: 6f0908f2
Author: demo-erp19
Date: 2026-12-19
Subject: ab_transfer/ FIX formatting issue

- Keep whole-piece purchase receipt quantities correctly formatted after pending returns.

Files changed:

- ab_transfer/models/pending_reservation.py
- ab_transfer/changelog.d/2026-12-19-net-purchase-piece-format.md

Current changes before commit:

- Print complete transfer slips with document number, date, both stores, products, batches, quantities, units, and signature spaces.
- Use verified batch conversion and explicit piece quantities without changing inventory or receipt state.
- Maintain Arabic and English report labels and print actions in both Arabic catalogs.
- Supply an optional authorized print snapshot for incoming Branch transfers through the existing status endpoint.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/README.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/printing.py
- ab_transfer/models/workflow.py
- ab_transfer/report/transfer_slip.xml
- ab_transfer/changelog.d/2026-12-21-transfer-slip-printing.md

Validation:

- Clean module installation and targeted upgrade passed on isolated Odoo 19 databases.
- English and Arabic PDFs passed, including 71 lines across three pages.
- Verified unit conversion, missing-value column alignment, unauthorized access rejection, and unchanged inventory/status.
- Checked both Arabic catalogs with msgfmt --check-format.
