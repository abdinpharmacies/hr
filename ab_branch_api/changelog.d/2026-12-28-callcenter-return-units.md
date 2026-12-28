## 37660650cbbbc4dfd5756d0847471e8d2819685a - emad-abdin-1 - 2026-12-26

Original commit subject: ab_branch_api/ UPD add stock group support

- Pass the selected stock group or explicit shortage to the Branch ledger during Call Center sales.

Files changed:
- `models/branch_api.py`
- `models/native_v2.py`
- `README.md`
- `changelog.d/2026-12-26-callcenter-stock-groups.md`

## Current changes before commit:

- Validate Call Center return units against the original sale line so corrected batches follow the same rules as POS returns.

Files changed:
- `models/native_v2.py`
- `changelog.d/2026-12-28-callcenter-return-units.md`
