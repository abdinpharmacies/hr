Current changes before commit:

- Use authenticated stores for replay, rollout and stock reports; show other balances only for explicitly configured totals stores.

Files changed:
- ab_central_sync_native/__manifest__.py
- ab_central_sync_native/changelog.d/2026-12-05-store-scope.md
- ab_central_sync_native/controllers/main.py
- ab_central_sync_native/models/access.py
- ab_central_sync_native/models/enrollment.py
- ab_central_sync_native/models/inventory_units.py
- ab_central_sync_native/models/rollout.py
- ab_central_sync_native/security/record_rules.xml

Recent commit: aed9f03b1 | emadco88 | 2026-12-05 | ab_central_sync_native/ FIX
