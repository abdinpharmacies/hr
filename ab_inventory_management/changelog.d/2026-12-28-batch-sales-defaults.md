Reference commit: `b8f88960` — demo-erp19 — 2026-12-28
Subject: feat(ab_inventory_management): implement batch-specific unit conversions and role restrictions

Current changes before commit:

- Use the verified batch selling default when resolving a correction that has no batch-specific selling revision.

Files changed:

- `ab_inventory_management/changelog.d/2026-12-28-batch-sales-defaults.md`
- `ab_inventory_management/models/submission.py`
