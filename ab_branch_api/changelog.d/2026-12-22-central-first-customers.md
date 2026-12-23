Commit: 3fe8a81d
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_branch_api/fix: allow Call Center native stock posting

- Allow authenticated, store-scoped Call Center users to pass native stock posting preflight.

Files changed:
- ab_branch_api/README.md
- ab_branch_api/changelog.d/2026-12-20-call-center-stock-posting.md
- ab_branch_api/models/native_v2.py

Current changes before commit:
- Register or find Call Center customers through Central with a stable Branch request token and explicit outage response.
- Import the exact Central customer through the existing filtered replication method before returning its Branch ID, with conflict and scope checks.
- Restore the normal customer cursor after the scoped import without modifying the replication module.
- Identify Central authentication and authorization failures in customer registration.
- Add Arabic translations for the new customer responses.

Files changed:
- ab_branch_api/models/native_v2.py
- ab_branch_api/models/routing.py
- ab_branch_api/i18n/ar.po
- ab_branch_api/i18n/ar_001.po
- ab_branch_api/changelog.d/2026-12-22-central-first-customers.md
