## Recent relevant commit

- Commit: `b26bdff4`
- Author: hossam elsheikh
- Date: 2026-11-08
- Original subject: refactor(ab_odoo_sync): synchronize canonical product units
- Keep the canonical product and unit model classifications in sync.

Files changed:

- ab_odoo_sync/models/ab_odoo_sync_rules.py
- ab_odoo_sync/models-classifications.md
- ab_odoo_sync/sync-rules.md

## Current changes before commit:

- Restrict snapshot references to IDs for all 32 shared master models without changing which models may be mirrored.

Files changed:

- ab_odoo_sync/models/ab_odoo_sync_rules.py
- ab_odoo_sync/changelog.d/2026-12-25-shared-master-reference-ids.md
