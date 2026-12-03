6ab307f0 | Hossam Elsheikh | 2026-12-03 | ab_central_sync/hide central POS and restrict sales and returns to branch submissions

- Move sales and returns entry to branch POS while retaining central configuration and reporting.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-03-central-sales-entry.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/access.py
- ab_central_sync/models/sales.py
- ab_central_sync/static/src/central_sales_actions.js
- ab_central_sync/workflow.md

Current changes before commit:

- Provide authenticated live replicas with complete or product-specific stock snapshots including existing posted opening balances, selling units and accepted transaction serials.
- Use the same store and origin checks as live inventory reads. Document initial setup, offline checkout and recovery.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-03-offline-checkout.md
- ab_central_sync/controllers/main.py
- ab_central_sync/guide.md
- ab_central_sync/models/operation.py
- ab_central_sync/workflow.md
