81b9b12b | Hossam Elsheikh | 2026-12-01 | ab_sales: Add Purchase Receiver role and restore POS line price badges

Current changes before commit:

- Let the employee-access module open a saved bill’s return screen before creating the draft. Keep the existing return action for installations without employee login.

Files changed:

- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py
