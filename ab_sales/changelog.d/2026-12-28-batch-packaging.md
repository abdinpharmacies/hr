## fae58c75 — emadco88 — 2026-12-26

Support cross-category batch recounts on Branch

- Support recounts between unit categories on Branch.

Files changed: `changelog.d/2026-12-26-cross-category-recount.md`, `models/stock_ledger.py`.

## Current changes before commit:

- Separate corrected packages in POS and distribution. Require a matching batch revision and use its conversion when selling boxes or individual units.
- Resolve returns using the original sale unit category and retain the original allocation evidence.

Files changed: `models/ab_sales_return_ui_api.py`, `models/stock_ledger.py`, `static/src/pos/pos_action.js`, `static/src/pos/pos_action.xml`, `static/src/pos/stock_distribution.js`, `static/src/pos/stock_distribution.xml`, `changelog.d/2026-12-28-batch-packaging.md`.
