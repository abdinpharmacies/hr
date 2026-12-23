Commit: 3fe8a81d
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_branch_api/fix: allow Call Center native stock posting

- Enabled Call Center native stock posting for authorized Branch sales and returns.

Files changed:
- ab_branch_api/README.md
- ab_branch_api/changelog.d/2026-12-20-call-center-stock-posting.md
- ab_branch_api/models/native_v2.py

Current changes before commit:
- Advertise automatic allocation for grouped-stock returns in the Branch return preview so Call Center sends the existing zero source choice.

Files changed:
- ab_branch_api/models/native_v2.py
- ab_branch_api/changelog.d/2026-12-23-grouped-return-preview.md
