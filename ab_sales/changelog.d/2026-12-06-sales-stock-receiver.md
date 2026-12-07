Current changes before commit:

- Make the sales stock receiver independent of `ab_central_sync`.
- Record stock request identities, results and scoped retries in `ab_sales_sync_request`.
- Serve live batch prices and totals; post sale, cancellation and return movements under the API user's inventory permissions.
- Confirm only released purchase movements in the existing purchase workflow.
- Allow the enrolled sales credential to list and confirm only the store's released receipts, without granting general Purchase access. Send the batch's verified reference conversion and price with the receipt.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/models/received_documents.py`
- `ab_sales/models/purchase.py`
- `ab_sales/models/__init__.py`
- `ab_sales/models/receiver.py`
- `ab_sales/security/groups_sales.xml`
- `ab_sales/security/ir.model.access.csv`
- `ab_sales/security/rules_sales.xml`
- `ab_sales/views/sales_receiver.xml`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/changelog.d/2026-12-06-sales-stock-receiver.md`

2aabafedd | emadco88 | 2026-12-05 | ab_sales: allow cashier treasury alongside the branch sales receiver

- Kept the Central cashier treasury installable with the Branch sales receiver.

Files changed: `ab_sales/__manifest__.py`.
