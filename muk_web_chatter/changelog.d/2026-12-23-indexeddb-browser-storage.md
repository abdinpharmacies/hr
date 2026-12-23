273d5e9f | emadco88 | 2026-11-23 | muk_web_chatter/ FIX old muk chatter

Current changes before commit:

- Persist existing notification visibility and chatter widths through a module-owned IndexedDB service without adding module dependencies.
- Copy legacy values without overwriting newer IndexedDB data; remove legacy keys only after confirmed migration. No Odoo schema, security, hook or dependency changes.

Files changed:

- muk_web_chatter/changelog.d/2026-12-23-indexeddb-browser-storage.md
- muk_web_chatter/static/src/chatter/chatter.js
- muk_web_chatter/static/src/core/browser_storage.js
- muk_web_chatter/static/src/views/form/form_renderer.js

Validation:

- All nine affected modules installed/upgraded successfully in isolated database codex_cashier_timezone_20261222 (eight initially, then the treasury module).
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks: migration, concurrent device identity, ordered writes, atomic updates, cross-tab signals, session clearing, quota failures, migration recovery and treasury reference/retry/cleanup safety.
- Actual English/Arabic Odoo assets loaded without failed modules, all storage services initialized and cashier handover save/read/cleanup passed.
- No new user-facing labels. Existing translations and permissions retained. Browser test artifacts are under /tmp/all-browser-storage/.
