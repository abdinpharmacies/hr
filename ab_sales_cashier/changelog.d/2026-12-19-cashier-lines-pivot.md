Reference commit: `9e15230b` — demo-erp19 — 2026-12-19
Subject: ab_accounting_cashier/ NEW for linkin cashier with accounting

Current changes before commit:
- Open Cashier Journal Lines without automatic grouping so users can choose their own grouping.
- Add a pivot that totals posted amounts by store (rows) and cashier account (columns).

Files changed:
- `__manifest__.py`
- `changelog.d/2026-12-19-cashier-lines-pivot.md`
- `views/journal.xml`
