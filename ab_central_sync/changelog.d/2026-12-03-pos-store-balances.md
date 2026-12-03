364e19bc | Hossam Elsheikh | 2026-12-03 | ab_central_sync/refactor priced products

- Validated the branch Priced setting against eligible central stock during sale synchronization.

Files changed:

- ab_central_sync/changelog.d/2026-12-03-pos-price-allocation.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/sales.py
- ab_central_sync/workflow.md

Current changes before commit:

- Add a read-only central availability endpoint for a single product across active stores in the API account’s companies.
- Return aggregate selling-unit quantities, distinguish unknown stock from zero and retain the existing permissions for detailed stock and transactions.
- Document the POS report and filters.

Files changed:

- ab_central_sync/changelog.d/2026-12-03-pos-store-balances.md
- ab_central_sync/controllers/main.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/workflow.md
