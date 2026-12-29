eb2b7ffe | emadco88 | 2026-12-28 | ab_branch_api/ Verified corrected units, POS refund parity and rejection checks in an isolated database.

- Native returns accept the original sold line's UoM category.

Files changed:
- `ab_branch_api/models/native_v2.py`
- `ab_branch_api/changelog.d/2026-12-28-callcenter-return-units.md`

Current changes before commit:

- Advertise an opt-in stock snapshot with Branch POS price options and verified selling units.
- Accept an exact batch group and its selling unit for native sales, with final allocation still checked by the Branch ledger.
- Read the original movement revision for remaining return quantities.

Files changed:
- `ab_branch_api/README.md`
- `ab_branch_api/changelog.d/2026-12-29-versioned-callcenter-stock.md`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/native_v2.py`
