364e19bc64c139f5873dee12061e98b95a1bc7eb | Hossam Elsheikh | 2026-12-03 | ab_central_sync/refactor priced products

- Preserve the branch product Priced setting during central sale replay and validate its pricing agreement.

Files changed:

- ab_central_sync/models/sales.py
- ab_central_sync/workflow.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/changelog.d/2026-12-03-pos-price-allocation.md

Current changes before commit:

- Fix pending-sale cancellation replay rejected for an authenticated Inventory Writer who is not a Settings administrator.
- Permit only server-owned sale_cancel replay in the authenticated store; preserve ordinary administrator checks and writer audit attribution.
- Verify the original rejected event can be retried without changing its identity or restoring stock twice; reject ordinary writer and forged-context cancellation calls.

Files changed:

- ab_central_sync/models/sales.py
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-03-cancellation-replay.md
