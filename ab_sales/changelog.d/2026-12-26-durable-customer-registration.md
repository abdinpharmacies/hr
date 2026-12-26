# Current changes before commit:

- Send the delivery flag and reuse the original customer registration identity for status and retries.
- Search the local customer copy so a new registration can start without reaching Central.
- Show separate queued, unconfirmed, and replication states. Only link the customer when Branch and Call Center can use the confirmed ID.
- Pull the exact ID through the installed replication service without altering the periodic replication checkpoint.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `models/ab_sales_branch_rpc_config.py`
- `models/branch_services.py`
- `static/src/pos/pos_action.js`
- `static/src/pos/pos_action.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-26-durable-customer-registration.md`
