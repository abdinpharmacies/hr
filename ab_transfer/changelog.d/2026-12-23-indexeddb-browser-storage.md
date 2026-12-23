a7042f6e | hager yasser | 2026-12-23 | ab_transfer/FIX: restore compact Print PDF button in transfer screens

Current changes before commit:

- Restore and save Transfer window layout preferences through IndexedDB.
- Copy legacy values without overwriting newer IndexedDB data; remove legacy keys only after confirmed migration. No Odoo schema, security, hook or dependency changes.

Files changed:

- ab_transfer/changelog.d/2026-12-23-indexeddb-browser-storage.md
- ab_transfer/static/src/transfer_window.js

Validation:

- All nine affected modules installed/upgraded successfully in isolated database codex_cashier_timezone_20261222 (eight initially, then the treasury module).
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks: migration, concurrent device identity, ordered writes, atomic updates, cross-tab signals, session clearing, quota failures, migration recovery and treasury reference/retry/cleanup safety.
- Actual English/Arabic Odoo assets loaded without failed modules, all storage services initialized and cashier handover save/read/cleanup passed.
- No new user-facing labels. Existing translations and permissions retained. Browser test artifacts are under /tmp/all-browser-storage/.
