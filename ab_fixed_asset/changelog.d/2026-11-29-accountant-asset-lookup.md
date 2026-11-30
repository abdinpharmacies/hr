Commit: `c1970139`  
Author: erp19  
Date: 2026-11-24  
Original commit subject: `ab_fixed_asset/ FIX acl`

- Enabled cross-branch reading for fixed asset accounting and management roles.

Files changed:
- `security/record_rules.xml`
- `changelog.d/2026-11-24-branch-read-roles.md`

## Current changes before commit:

- Allow Accounting → Accountant to look up asset headers across stores when selecting a fixed asset on a journal line. This grant is read-only.

Files changed:
- `security/record_rules.xml`
- `security/ir.model.access.csv`
- `changelog.d/2026-11-29-accountant-asset-lookup.md`
