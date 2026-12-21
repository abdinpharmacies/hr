56cfccd4 | emadco88 | 2026-12-19 | REFACTOR use json_metadata and json_message compatible with central api

- Keep Branch transfer synchronization compatible with Central API messages.

Files changed:

- ab_transfer/changelog.d/2026-12-19-branch-sync-v2.md
- ab_transfer/models/workflow.py

Current changes before commit:

- Add Expired items and Other to the shared Transfer POS reason options, including legacy draft submission and history labels.
- Translate both labels for Arabic, reusing the existing Other translation, and bump the module version.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-21-transfer-reasons.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/static/src/stock_move_reason.js
