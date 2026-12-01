bb883b2c | Hossam Elsheikh | 2026-11-17 | ab_branch_sync/DOCS: clarify inventory origin serials and user-form changes

- Documented inventory origin serials and user-form changes.

Current changes before commit:

- Keep checkout available during full stock downloads and preserve targeted stock checks on sale submission.
- Publish consistent cache pages together, batch product lookups and retry a brief checkout lock conflict with the existing invoice token.

- Fetch POS balances in batches while preserving per-product reservations, sparse acknowledgments and expiry.
- Skip full downloads when central confirms the published store snapshot. Refresh visible balances when another till reserves stock.

- Supply saleable local batches to the POS line refresh so price suggestions include outstanding till reservations.

Files changed:

- ab_branch_sync/models/cache.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-11-30-pos-snapshot.md
