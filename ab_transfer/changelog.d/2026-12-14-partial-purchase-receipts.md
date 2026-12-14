e771594a | demo-erp19 | 2026-12-07 | ab_transfer/ UPD Add Central branch transfer receiver

- List released purchases alongside transfers in pending stock.

Current changes before commit:

- Show a purchase as soon as Central releases one line. Use the same lines and revision as the purchase receipt screen.
- Include each purchase's invoice date in the pending stock list.

Verified both lists, counts, pagination and store restrictions with multiple partially released purchases in isolated Odoo 19 databases.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/changelog.d/2026-12-14-partial-purchase-receipts.md
