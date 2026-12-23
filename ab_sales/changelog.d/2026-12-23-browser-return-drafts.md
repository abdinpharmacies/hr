Reference commit: `23fb1060` — emadco88 — 2026-12-22
Subject: ab_sales/FIX: widen return dialogs on desktop

Current changes before commit:

- Save compact sales-return drafts in browser IndexedDB instead of writing localStorage on each keystroke. No server draft storage or Odoo schema changes.
- Preserve edits in memory on failure, show saving status, retry automatically after editing or connectivity restoration and warn before leaving unsaved edits.
- Migrate existing localStorage drafts without changing request tokens; retain unreadable or divergent legacy copies.
- Serialize writes with transactional revision checks and deletion tombstones to prevent stale-tab overwrites and resurrection.
- Commit the original checking token before submission and retain Check Return recovery for uncertain results.
- Keep the original return-screen buttons only: remove the proposed backup export/import features and all added action buttons.
- Append only the remaining Arabic status/error labels using exported Odoo POT references, preserving pre-existing translation entries.

Files changed:

- ab_sales/README.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/static/src/sales_return/return_draft_storage.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/changelog.d/2026-12-23-browser-return-drafts.md

Validation:

- Firefox 156 and Chrome each passed 21 checks for full localStorage, IndexedDB persistence, legacy migration, stale-tab conflicts, discard tombstones, failed transactions, disabled storage and recovery, retained edits, unsafe submission blocking and original-token checking recovery.
- Verified XML button handlers exactly match the original return screen, with no backup/file input or new action buttons.
- Targeted ab_sales upgrades passed in isolated database codex_cashier_timezone_20261222. Actual English/Arabic Odoo assets loaded without failed modules, including the revised Arabic storage error.
- JavaScript/XML syntax, both msgfmt --check-format checks and Git whitespace checks passed.
- Validation scripts/logs retained outside the addon under /tmp/return-draft-fix/. No business database upgrade, deployment or test files shipped in the addon.
