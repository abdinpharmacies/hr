8ba317a7 | emadco88 | 2026-12-08 | ab_sales_cashier UPD settle locally posted sales and returns

Current changes before commit:

- Keep cashier settlement local and allow optional queue delivery of detailed journal entries and close declarations.
- Exclude handover summaries from posted account balances.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-08-cashier-delivery.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_workflow.py
