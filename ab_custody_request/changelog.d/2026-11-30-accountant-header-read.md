Commit: `1ba11b46`
Author: hager yasser
Date: 2026-11-18
Original commit subject: `ab_custody_request/fix: prevent crash when opening new custody request config windows`

- Fixed opening a new custody request configuration window.

Files changed:
- `models/ab_custody_request_config.py`
- `changelog.d/2026-11-18-approval-window-drafts.md`

Current changes before commit:
- Allow Accounting → Accountant to read custody request headers at every status. This grant adds no write, create, or delete permissions.

Files changed:
- `security/ir.model.access.csv`
- `security/record_rules_ab_custody_request_header.xml`
- `changelog.d/2026-11-30-accountant-header-read.md`
