## 4786dfadbc6e40fafdf82a4ac25c1006d5c4636f - emadco88 - 2026-12-26

Original commit subject: ab_sales/Fix: send Call Center master records by Odoo ID

- Send customer and other shared master references by their exact Odoo IDs.

Files changed:
- `models/ab_sales_branch_api_client.py`

## Current changes before commit:

- Include the selected Callcenter customer's code with its shared ID in new Branch sale requests so the updated Branch API verifies the same customer when a bill changes branches.

Files changed:
- `models/ab_sales_branch_api_client.py`
- `changelog.d/2026-12-29-customer-reference-code.md`
