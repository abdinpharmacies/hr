bd3128c62 | erp19 | 2026-12-22 | ab_sales_cashier/ FIX rounding issue preventing posting lines

- Match source documents at the store's currency precision.

Files changed (Central receiver):

- ab_sales_cashier/models/journal_mirror.py

Current changes before commit:

- Resolve Branch employee codes to the Central working employee with the highest ID for incoming journals and treasury transfers. Keep rejecting a provided code when no eligible working employee matches.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-22-working-cashier-employee.md
- ab_sales_cashier/models/journal_mirror.py
