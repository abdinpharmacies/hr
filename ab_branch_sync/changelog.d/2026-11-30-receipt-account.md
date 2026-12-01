bb883b2c | Hossam Elsheikh | 2026-11-17 | ab_branch_sync/DOCS: clarify inventory origin serials and user-form changes

- Documented branch inventory enrollment and account configuration.

Current changes before commit:

- Tell POS receivers when the branch API key and central purchase receipt account do not match. Connection interruptions retain the existing retry message.

Files changed:

- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/changelog.d/2026-11-30-receipt-account.md
