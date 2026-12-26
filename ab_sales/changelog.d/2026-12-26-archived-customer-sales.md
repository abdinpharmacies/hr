# Current changes before commit:

- Find archived customers in POS phone lookup and mark them as archived.
- Allow a selected archived customer to be sent to Branch by its existing Odoo ID without changing its archive status.
- Continue rejecting ambiguous phone matches instead of selecting one automatically.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/ab_sales_branch_api_client.py`
- `models/branch_services.py`
- `static/src/pos/pos_action.xml`
- `changelog.d/2026-12-26-archived-customer-sales.md`
