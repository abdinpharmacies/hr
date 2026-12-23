dc7be1d0 | Mohamed Fawzy | 2026-08-26 | ab_widgets/style: improve user experience and ui

Current changes before commit:

- Provide an IndexedDB browser-storage service with transactional updates, startup hydration, stable identity creation and cross-tab notifications, including the treasury ab.cashier. legacy namespace.
- Restore existing widget keyboard preferences from migrated IndexedDB values without overriding native browser storage.
- Copy legacy values without overwriting newer IndexedDB data; remove legacy keys only after confirmed migration. No Odoo schema, security, hook or dependency changes.

Files changed:

- ab_widgets/__manifest__.py
- ab_widgets/changelog.d/2026-12-23-indexeddb-browser-storage.md
- ab_widgets/static/src/ab_many2x_keyboard_map_patch.js
- ab_widgets/static/src/browser_storage.js

Validation:

- All nine affected modules installed/upgraded successfully in isolated database codex_cashier_timezone_20261222 (eight initially, then the treasury module).
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks: migration, concurrent device identity, ordered writes, atomic updates, cross-tab signals, session clearing, quota failures, migration recovery and treasury reference/retry/cleanup safety.
- Actual English/Arabic Odoo assets loaded without failed modules, all storage services initialized and cashier handover save/read/cleanup passed.
- No new user-facing labels. Existing translations and permissions retained. Browser test artifacts are under /tmp/all-browser-storage/.
