dba114db | emadco88 | 2026-12-08 | ab_transfer UPD redesign Transfer POS and unify Pending Stock receipts

- The POS Pending Stock window brings purchase and transfer receipts together.

Current changes before commit:

- Allow authorized employees to reject a pending purchase with a required reason.
- Keep the reason available if Central cannot confirm and refresh the pending list after a decision.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-08-pos-purchase-rejection.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
