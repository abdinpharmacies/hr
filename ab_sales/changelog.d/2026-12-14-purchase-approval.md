03d1e91e | Hossam Elsheikh | 2026-12-14 | ab_sales/ FIX support partial purchase releases and resending rejected lines without duplicate stock posting

- Show Branch only the lines Central has released and keep the invoice pending until the last receipt.

Files changed:

- ab_sales/changelog.d/2026-12-14-partial-purchase-receipts.md
- ab_sales/models/receipt_batches.py
- ab_sales/models/receiver.py

Current changes before commit:

- Require Purchase Approval before Central releases an invoice to a store that receives Branch sales.
- Preserve the Branch decision for the entire released batch.

Verified in isolated Odoo 19 tests. Data Entry could not release the invoice. After Branch rejected two lines, an approver resent each line separately and the invoice closed on the final receipt.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-14-purchase-approval.md
- ab_sales/models/purchase.py
