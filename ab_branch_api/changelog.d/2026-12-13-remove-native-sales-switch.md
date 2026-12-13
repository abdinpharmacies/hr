# Remove the native sales store switch

Recent module commit: 3df93d21 | Alhassan Hossny | 2026-12-10 | ab_branch_api/feat: post Call Center sales and returns through native Branch stock

Current changes before commit:

- Remove the per-store native sales switch and its write gate.
- Remove the switch and posting flags from capabilities while retaining stock readiness and operation checks.
- Delete the obsolete store view during module upgrade and update the connection guide.

Files changed:

- `ab_branch_api/README.md`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/native_v2.py`
- `ab_branch_api/views/api_views.xml`
