# Current changes before commit:

- Read live stock for the POS popup from the same read-only Central endpoint as Branch POS.
- Use the three Central Sales connection parameters and the local replica identity, not the replication key or an extra sales serial setting.
- Do not show a saved Central snapshot when Central explicitly denies access. Keep the inline Branch cache and checkout stock behavior unchanged.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `models/ab_sales_central_balance.py`
- `models/ab_product_balance_wizard.py`
- `models/ab_sales_all_store_balance.py`
- `changelog.d/2026-12-26-central-stock-popup.md`
