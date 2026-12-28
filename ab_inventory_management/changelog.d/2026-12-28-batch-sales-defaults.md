Reference commit: `2bca52cd` — emadco88 — 2026-12-27
Subject: ab_inventory_management/batch correction implementation

Current changes before commit:

- Use the verified batch selling default when resolving a correction that has no batch-specific selling revision.

Files changed:

- `ab_inventory_management/changelog.d/2026-12-28-batch-sales-defaults.md`
- `ab_inventory_management/models/submission.py`
