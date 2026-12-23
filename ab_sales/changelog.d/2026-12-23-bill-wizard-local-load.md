Commit: 60bb3163
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_sales/fix: refresh native bills independently of historical Branch connections

- Refreshed native bill statuses without requiring historical Branch connections.

Files changed:
- ab_sales/changelog.d/2026-12-19-bill-status-refresh.md
- ab_sales/models/local_bills.py

Current changes before commit:
- Load local Bill Wizard records without waiting for Branch status checks or printer options.
- Refresh only visible Call Center sales and returns when Search is selected.
- Exclude historical sale requests from status refresh and skip bills locked by another status update.

Files changed:
- ab_sales/models/branch_bills.py
- ab_sales/models/local_bills.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.js
- ab_sales/changelog.d/2026-12-23-bill-wizard-local-load.md
