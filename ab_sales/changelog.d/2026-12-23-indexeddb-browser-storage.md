3fa7c822 | hager yasser | 2026-12-23 | ab_sales/FIX:  use IndexedDB for sales-return drafts and preserve edits on storage failure

Current changes before commit:

- Move POS shared recovery signals, UI/filter preferences and receipt sound preferences to IndexedDB.
- Keep per-tab sessionStorage workspaces and existing server draft backups unchanged; merge shared safety values transactionally.
- Keep the specialized return-draft IndexedDB store and legacy migration path unchanged.
- Copy legacy values without overwriting newer IndexedDB data; remove legacy keys only after confirmed migration. No Odoo schema, security, hook or dependency changes.

Files changed:

- ab_sales/changelog.d/2026-12-23-indexeddb-browser-storage.md
- ab_sales/static/src/add_products/add_products_action.js
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/purchase_receipt_dialog.js

Validation:

- All nine affected modules installed/upgraded successfully in isolated database codex_cashier_timezone_20261222 (eight initially, then the treasury module).
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks: migration, concurrent device identity, ordered writes, atomic updates, cross-tab signals, session clearing, quota failures, migration recovery and treasury reference/retry/cleanup safety.
- Actual English/Arabic Odoo assets loaded without failed modules, all storage services initialized and cashier handover save/read/cleanup passed.
- No new user-facing labels. Existing translations and permissions retained. Browser test artifacts are under /tmp/all-browser-storage/.
