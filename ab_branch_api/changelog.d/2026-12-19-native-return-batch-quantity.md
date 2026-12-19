# Keep native return batch quantities numeric

Recent module commit: c8e4d61e | Alhassan Hossny | 2026-12-13 | ab_branch_api/refactor: remove native sales store switch

Current changes before commit:

- Calculate returnable batch quantities with compatible decimal operands and send a JSON number.

Files changed:

- `ab_branch_api/models/native_v2.py`
- `ab_branch_api/changelog.d/2026-12-19-native-return-batch-quantity.md`
