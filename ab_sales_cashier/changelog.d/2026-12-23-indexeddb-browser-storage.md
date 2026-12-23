f88826c2 | Hossam Elsheikh | 2026-12-23 | ab_sales_cashier/Added Transfer Destinations to the Branch Cashier Accounts table. Cash and Wallet rows show their configured destinations as read-only tags.

Current changes before commit:

- Persist sorting, cached sessions, stable device identity and handover drafts in IndexedDB.
- Initialize the stable device identity before rendering without changing the synchronous login interface.
- Await handover draft commits before returning save success and compare references transactionally during cleanup.
- Copy legacy values without overwriting newer IndexedDB data; remove legacy keys only after confirmed migration. No Odoo schema, security, hook or dependency changes.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-23-indexeddb-browser-storage.md
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/handover_draft_cache.js

Validation:

- All nine affected modules installed/upgraded successfully in isolated database codex_cashier_timezone_20261222 (eight initially, then the treasury module).
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks: migration, concurrent device identity, ordered writes, atomic updates, cross-tab signals, session clearing, quota failures, migration recovery and treasury reference/retry/cleanup safety.
- Actual English/Arabic Odoo assets loaded without failed modules, all storage services initialized and cashier handover save/read/cleanup passed.
- No new user-facing labels. Existing translations and permissions retained. Browser test artifacts are under /tmp/all-browser-storage/.
