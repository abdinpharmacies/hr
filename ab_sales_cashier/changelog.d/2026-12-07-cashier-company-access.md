## Current changes before commit:

- Remove user-level inventory store filters from Central Cashier rules.
  Preserve company restrictions where they already apply and keep all
  Cashier group permissions unchanged.

Files changed:

- `ab_sales_cashier/security/record_rules.xml`
- `ab_sales_cashier/changelog.d/2026-12-07-cashier-company-access.md`
