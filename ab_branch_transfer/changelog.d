Current changes before commit:

- Add native branch POS transfer requests, dispatch, partial receipts, cancellation, and decline using the existing Central transfer service.
- Authorize the employee and store on every call; integrate the launcher without replacing the POS action.
- Restore the pending confirmation in the same tab after a reload and retry with the original key.

Files changed:

- ab_branch_transfer/__init__.py
- ab_branch_transfer/__manifest__.py
- ab_branch_transfer/models/__init__.py
- ab_branch_transfer/models/transfer.py
- ab_branch_transfer/static/src/transfers.js
- ab_branch_transfer/static/src/transfers.xml
- ab_branch_transfer/i18n/ar.po
- ab_branch_transfer/i18n/ar_001.po
- ab_branch_transfer/README.md
- ab_branch_transfer/changelog.d
