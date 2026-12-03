4ae32e64 | Hossam Elsheikh | 2026-12-03 | ab_central_sync/refactor

- Clarify the employee permissions used for transfers.

Files changed:

- ab_central_sync/changelog.d/2026-12-03-native-sales-transfers.md
- ab_central_sync/workflow.md

Current changes before commit:

- Hide local sales, cashier and return entry points on central. Open the Sales dashboard when staff follow an old till shortcut, and retain central configuration, sales reports and synchronization review.
- Accept sale and return postings through the authenticated branch workflow. Reject manual document creation, submission, cancellation and direct status changes on central.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-03-central-sales-entry.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/access.py
- ab_central_sync/models/sales.py
- ab_central_sync/static/src/central_sales_actions.js
- ab_central_sync/workflow.md
