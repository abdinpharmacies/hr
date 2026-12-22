Commit: 3ce2ffa7f
Author: demo-erp19
Date: 2026-12-08
Original subject: ab_sales/ UPD inherit stock and cashier API roles for Settings administrators

- Let Settings administrators inherit the Central sales receiver and stock API roles.

Files changed:

- `ab_sales/security/groups_sales.xml`

Current changes before commit:

- Define a Central Sales Stock Operator group with the Branch XML ID so replication can carry its assignments.
- Keep the group independent of Central stock API permissions and translate its label in both Arabic locales.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/changelog.d/2026-12-22-branch-stock-operator-replication.md`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/security/groups_sales.xml`
