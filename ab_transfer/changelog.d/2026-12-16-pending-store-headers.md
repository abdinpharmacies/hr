c74b5275 | emadco88 | 2026-12-16 | ab_transfer/FIX: keep dashboard available during Central outages

- Kept the local dashboard usable when Central counts are unavailable.

Files changed:

- ab_transfer/models/pending_receipt.py

Current changes before commit:

- Show read-only Pending Store balances in backend Pending Stock, grouped by inventory header and batch for the authorized store.
- Include headerless balances under Uncategorized and retain existing receipt and transfer actions.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-store-headers.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
