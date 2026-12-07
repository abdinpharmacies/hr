## Current changes before commit:

- Determine transfer enrollment from the replica's Allowed Sales Stores
  without a separate inventory store assignment on its API user.
- Remove obsolete Central user-store rules while retaining company rules
  on the transfer reports and their lines.

Files changed:

- `ab_transfer/models/workflow.py`
- `ab_transfer/security/record_rules.xml`
- `ab_transfer/changelog.d/2026-12-07-replica-transfer-scope.md`
