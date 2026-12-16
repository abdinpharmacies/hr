dba114db | emadco88 | 2026-12-08 | ab_transfer UPD redesign Transfer POS and unify Pending Stock receipts

- Added a local-stock product catalog to Transfer POS.

Files changed:

- ab_transfer/models/pending_receipt.py

Current changes before commit:

- Restore Transfer POS product search and batch costs for transfer managers by using the current Branch batch reference.

Files changed:

- ab_transfer/models/pending_receipt.py
- ab_transfer/changelog.d/2026-12-16-pos-catalog-batch-reference.md
