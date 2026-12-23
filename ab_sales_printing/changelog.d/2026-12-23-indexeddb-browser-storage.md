34daa20b | hager yasser | 2026-09-23 | ab_sales_printing/feat(#2289): add sales printing bridge module

Current changes before commit:

- Persist existing printer and paper-format preferences in IndexedDB without changing print actions.
- Copy legacy values without overwriting newer IndexedDB data; remove legacy keys only after confirmed migration. No Odoo schema, security, hook or dependency changes.

Files changed:

- ab_sales_printing/changelog.d/2026-12-23-indexeddb-browser-storage.md
- ab_sales_printing/static/src/bill_wizard/bill_wizard_action.js

Validation:

- All nine affected modules installed/upgraded successfully in isolated database codex_cashier_timezone_20261222 (eight initially, then the treasury module).
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks: migration, concurrent device identity, ordered writes, atomic updates, cross-tab signals, session clearing, quota failures, migration recovery and treasury reference/retry/cleanup safety.
- Actual English/Arabic Odoo assets loaded without failed modules, all storage services initialized and cashier handover save/read/cleanup passed.
- No new user-facing labels. Existing translations and permissions retained. Browser test artifacts are under /tmp/all-browser-storage/.
