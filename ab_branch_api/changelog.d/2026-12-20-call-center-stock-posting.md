Commit: 58ce3b51
Author: Alhassan Hossny
Date: 2026-12-19
Original commit subject: ab_branch_api/fix: calculate returnable batch quantities with Decimal

- Corrected native return batch quantity calculations.

Files changed:
- ab_branch_api/models/native_v2.py
- ab_branch_api/changelog.d/2026-12-19-native-return-batch-quantity.md

Current changes before commit:
- Allow an active internal Call Center key owner to pass native posting preflight only inside the authenticated, store-scoped Branch request.
- Document the posting role exception and the checks retained for other callers.

Files changed:
- ab_branch_api/models/native_v2.py
- ab_branch_api/README.md
- ab_branch_api/changelog.d/2026-12-20-call-center-stock-posting.md
