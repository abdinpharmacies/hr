624b0d0a5 | demo-erp19 | 2026-12-23 | ab_transfer: Show and filter pending inventory by net batch status

- Added badges and filters that distinguish pending stock, empty balances, and balances needing review.

Files changed: `__manifest__.py`, `changelog.d/2026-12-23-pending-inventory-badges.md`, `changelog.d/2026-12-23-pending-inventory-filters.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/pending_reservation.py`, `static/src/pending_inventory_list.js`, `static/src/pending_inventory_list.xml`, `static/src/reservation_balances.js`, `static/src/reservation_balances.xml`, `views/transfer.xml`.

Current changes before commit:

- Allow Purchase Data Entry to send verified zero-quantity opening batches from the Pending Inventory action menu.
- Let the owning Branch acknowledge the registration once, without changing sellable quantities or normal positive-quantity receipts.
- The targeted Central upgrade passed. Rollback-only checks on `O10122` covered the deployed Arabic action, Data Entry and denied access, exact zero, wrong store, and repeat acknowledgement.

Files changed: `changelog.d/2026-12-23-zero-opening-registration.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/standalone_receipt.py`, `models/workflow.py`, `views/transfer.xml`.
