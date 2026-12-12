2a1b411e | emadco88 | 2026-12-10 | Track Branch sales, stock, and cashier sync separately

- Branch sales, stock and cashier delivery now have independent sync status.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-09-pos-reconcile-layout.md
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_window.xml

Current changes before commit:

- Submit new and saved transfers in one step. Unrelated pending stock operations no longer block a new transfer from the sending store.
- Preserve selected batch availability checks, PIN role and store permissions, sender reservations, Central's paired movements, and original request retry.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-12-submit-transfer.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
- ab_transfer/views/transfer.xml
