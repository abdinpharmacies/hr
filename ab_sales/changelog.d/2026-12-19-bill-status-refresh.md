# Refresh current bills without historical connection warnings

Recent module commit: 8230d311 | Alhassan Hossny | 2026-12-15 | ab_sales/fix: allow scoped stores and refresh Branch returns

Current changes before commit:

- Refresh native bills even when disconnected historical bills exist in other stores.
- Keep the local status of historical bills when their original Branch connection is absent or changed.
- Continue warning when a genuine native status refresh fails.

Files changed:

- `ab_sales/models/local_bills.py`
- `ab_sales/changelog.d/2026-12-19-bill-status-refresh.md`
