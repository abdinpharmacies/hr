43b52ae6 | Hossam Elsheikh | 2026-12-17 | ab_sales_cashier/Updated Drawer Handover in Branch’s ab_sales_cashier.

- Updated the Branch cashier drawer handover workflow.

Files changed:

- ab_sales_cashier/models/journal_workflow.py

Current changes before commit:

- Allow a verified historical return from the optional addon to use the existing refund journal.
- Keep normal wallet, employee, original-store, and duplicate-payment checks.

Files changed:

- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/changelog.d/2026-12-19-historical-return-refunds.md
