# Replication stock provider

## Current changes before commit:

- Route existing live stock checks through the configured snapshot provider while preserving the current tabs, company/branch checks and cart reservation flow.
- Report zero availability after a failed replication read, preserving the previous snapshot without falling back to E-Plus.
- Keep live-stock regression fixtures compatible with a replica test database and cover the replication failure path.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-24-replica-stock-provider.md`
- `ab_ecommerce_storefront/models/live_stock.py`
- `ab_ecommerce_storefront/tests/test_live_stock.py`

Validation:

- 49 combined replication and live-stock tests pass on isolated `codex_replica_stock_20261224`; no new storefront UI strings.
- Deployment target: proxmox-4 demo only. Preserve disabled cron, email, payment and outbound connections. The configured replication cadence remains six hours.

Commit: `0cc36c17`
Author: Mohamed Fawzy
Date: 2026-12-23
Original subject: `ab_ecommerce_storefront/FIX: cancel image uploads when closing the wizard`

User-facing changes:

- Cancel unfinished image uploads when closing their wizard and keep the upload lifecycle scoped to the image tooling.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-23-image-upload-lifecycle.md`
- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
