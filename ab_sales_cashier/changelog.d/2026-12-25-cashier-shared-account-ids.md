## Recent relevant commit

- Commit: `028b1520`
- Author: erp19
- Date: 2026-12-24
- Original subject: ab_sales_cashier/ FIX zero value in contract cust_pay 0
- Central accepts the original zero-payment journal identity without moving money.

Files changed:

- ab_sales_cashier/models/journal_mirror.py

## Current changes before commit:

- Resolve cashier journal lines, handover declarations, and treasury transfers by exact shared account ID within the store scope.
- Preserve the historical fingerprints so already accepted operations can be acknowledged again without reposting.

Files changed:

- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/models/journal_mirror.py
- ab_sales_cashier/changelog.d/2026-12-25-cashier-shared-account-ids.md
