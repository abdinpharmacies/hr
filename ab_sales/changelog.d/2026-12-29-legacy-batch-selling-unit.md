f983fe11 | emadco88 | 2026-12-29 | ab_sales/ UPD explicit error message

- Demo Branch POS offers the recorded selling package for legacy batches with a mismatched catalog UoM.

Files changed relevant to this backport:
- `ab_sales/models/stock_ledger.py`
- `ab_sales/changelog.d/2026-12-29-legacy-batch-selling-unit.md`

Current changes before commit:

- Backport the verified recorded unit fallback for batches with no selling UoM when the catalog category is incompatible. Do not change the catalog or receipt records.

Files changed:
- `ab_sales/models/stock_ledger.py`
- `ab_sales/changelog.d/2026-12-29-legacy-batch-selling-unit.md`
