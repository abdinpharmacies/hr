Commit: c50a30a3
Author: Alhassan Hossny
Date: 2026-12-22
Original commit subject: ab_sales/fix: show all Central store balances in the POS popup

- Show all Central store balances in the POS popup, with saved balances during a Central outage.

Files changed:
- ab_sales/changelog.d/2026-12-22-call-center-popup-branch-balances.md
- ab_sales/models/ab_product_balance_wizard.py
- ab_sales/models/ab_sales_central_balance.py
- ab_sales/static/src/pos/pos_action.js

Current changes before commit:
- Register customers through the selected Branch's Central-first endpoint and reuse the existing Call Center POS customer selection and sale submission flow.
- Keep a local Call Center customer copy after Branch confirms the Central import, using the existing customer code for Branch lookup at sale submission.
- Save entered customer details without a customer record when Central is confirmed unavailable; keep selection pending when import fails.
- Add English and Arabic messages for the customer flow.

Files changed:
- ab_sales/models/ab_sales_branch_rpc_config.py
- ab_sales/models/branch_services.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-22-central-first-customers.md
