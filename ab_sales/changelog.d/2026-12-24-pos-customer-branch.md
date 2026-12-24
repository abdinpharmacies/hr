Commit: 69fdfbfff15c5a4db076e8c8c936d1bd55d2576e
Author: Alhassan Hossny
Date: 2026-12-23
Original commit subject: ab_sales/feat: register customers for offline Call Center sales

- Let Call Center bills retain entered customer details when Central is unavailable.

Files changed:
- ab_sales/changelog.d/2026-12-22-central-first-customers.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_branch_rpc_config.py
- ab_sales/models/branch_services.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml

Current changes before commit:

- Use the POS-selected branch automatically in the customer lookup dialog opened from the POS or bill submission form.
- Show the assigned branch without requiring another selection; keep the existing customer lookup, validation, and creation calls unchanged.

Files changed:
- ab_sales/changelog.d/2026-12-24-pos-customer-branch.md
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
