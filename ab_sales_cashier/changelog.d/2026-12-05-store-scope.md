Current changes before commit:

- Look up the active company’s cashier balance and record that company at closing, independently of the store master.

Files changed:
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-store-scope.md
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/security/record_rules.xml

Recent commit: 61777edfe | Hossam Elsheikh | 2026-12-03 | ab_sales_cashier/block direct cashier payments and refunds on central
