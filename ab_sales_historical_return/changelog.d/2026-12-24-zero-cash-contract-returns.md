bbf96274 | demo-erp19 | 2026-12-22 | ab_sales_historical_return/ FIX historical return

- Received historical return audit receipts and verified inventory delivery.

Files changed:
- ab_sales_historical_return/models/historical_sales.py

Current changes before commit:

- Accept zero-amount historical return receipts only with positive validated stock rows.
- Preserve negative-amount rejection, stock scope validation, and duplicate fingerprints.

Files changed:
- ab_sales_historical_return/models/historical_sales.py
- ab_sales_historical_return/changelog.d/2026-12-24-zero-cash-contract-returns.md

Validation:
- Passed 20 targeted control-flow checks and 15 Branch ORM checks; the targeted Branch test-database upgrade passed.
- On isolated server copies, bill 4313733 produced one +8-piece Branch credit and one matching Central credit; repeated delivery did not duplicate either movement or change cashier record counts.
- Central receipt/inventory testing required a test-only stub for the unrelated stock-revision step: live erp19 and its copy lack the existing ab_sales_stock_revision table. No production workaround was added.
- Production rollout remains blocked by that existing Central schema prerequisite; neither live module was changed.
