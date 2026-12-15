# Select scoped stores before Branch verification

Recent module commit: 3dd17839d209da97baaabae9a5dd2ad31fa2acd3 | Alhassan Hossny | 2026-12-14 | ab_employee_access_sales: match replica fallback

- Kept the replica fallback for stores when its allowed list is empty.

Files changed:

- `ab_employee_access_sales/changelog.d/2026-12-14-production-replica-scope.md`
- `ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py`

Current changes before commit:

- Make all active, sales enabled stores within replica and employee scope selectable without waiting for Branch verification.
- Preserve connection readiness and failure state in the store payload for the POS status display.
- Deny store selection when no replica is configured.

Files changed:

- `ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py`
