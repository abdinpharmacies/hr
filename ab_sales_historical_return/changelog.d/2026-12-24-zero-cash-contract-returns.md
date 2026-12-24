0aeb667a | emadco88 | 2026-12-22 | ab_sales_historical_return/ FIX historical return

- Posted historical stock credits locally and delivered audit receipts through the existing queue.

Files changed:
- ab_sales_historical_return/models/historical_return.py

Current changes before commit:

- Allow zero refunds only for verified zero-customer-payment contract bills with physical stock credits.
- After Central acknowledgement, save zero-cash returns without a cashier or wallet posting; keep inventory delivery independent.
- Preserve original-token retries, prior-return limits, PIN checks, and batch validation.

Files changed:
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/changelog.d/2026-12-24-zero-cash-contract-returns.md

Validation:
- Passed 20 targeted control-flow checks and 15 Branch ORM checks; the targeted Branch test-database upgrade passed.
- On isolated server copies, bill 4313733 produced one +8-piece Branch credit and one matching Central credit; repeated delivery did not duplicate either movement or change cashier record counts.
- Central receipt/inventory testing required a test-only stub for the unrelated stock-revision step: live erp19 and its copy lack the existing ab_sales_stock_revision table. No production workaround was added.
- Production rollout remains blocked by that existing Central schema prerequisite; neither live module was changed.
