# Current changes before commit:

- Send exact Odoo IDs when submitting bills and promotions, reading Branch balances or sales-day data, and preparing and submitting returns.
- Preserve selected existing customers by ID and stop silently dropping their bill references.
- Require ID-capable Branch APIs; observe earlier native attempts without rewriting or resending their frozen payloads.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `models/ab_sales_branch_api_client.py`
- `models/ab_sales_branch_rpc_config.py`
- `models/bill_corrections.py`
- `models/branch_services.py`
- `models/local_bills.py`
- `changelog.d/2026-12-26-callcenter-master-ids.md`
