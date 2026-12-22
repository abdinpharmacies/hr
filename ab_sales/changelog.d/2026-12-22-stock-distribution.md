7fba508f | hager yasser | 2026-12-22 | ab_sales/FIX: fix POS duplicate and price selection, improve line actions

- Fixed Duplicate context, numeric price extension compatibility and compact invoice-line actions in the preceding commit.

Files changed in reference commit:
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.scss
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/zz_pos_unavailable_reason_patch.js
- ab_sales/changelog.d/2026-12-22-pos-duplicate-ui-fix.md

Current changes before commit:

- Add group-level distribution through F8 or before Pre-Submit when aggregate group allocation is invalid. Valid manual distributions proceed unchanged.
- Keep Duplicate visible on editable lines and add a blank-quantity manual line without opening distribution.
- Suggest only overflow redistribution in original-source group order; preserve valid lines, units, identities and positions, and show proposed line prices and totals before applying.
- Limit Sold Without Stock to the actual product-wide deficit. Preserve group and stock/shortage mode in existing JSON; shortage rows do not debit stock or consume displayed availability.
- Guard proposal application against draft/store changes and repeated Submit. Enter applies a verified proposal; Cancel/Escape leaves it unapplied.
- Revalidate new allocations under the Branch stock lock and reject stale distributions without committing partial invoices or choosing replacement groups/prices.
- Reconcile only newly available quantities in the original group and retain outstanding balances; payment does not deduct again.
- Automatically load return rows and remove manual batch selection and Load Lines for all return paths. Grouped returns retain one original sale line; legacy returns show fixed batch rows and a separate verified financial-only row.
- Return undelivered quantities financially first and reduce outstanding shortages, then credit only actual original sources in descending source-reference order. Enforce aggregate original-line limits including earlier unpaid returns.
- Preserve batch references in legacy read-only return details and add Arabic messages in both supported catalogs.

Files changed:
- ab_sales/README.md
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/stock_distribution.js
- ab_sales/static/src/pos/stock_distribution.xml
- ab_sales/static/src/pos/zz_pos_unavailable_reason_patch.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-22-stock-distribution.md

Validation record:
- Before the user's instruction to stop creating test data, isolated validation covered the four distribution cases, actual OWL dialog and POS keyboard events, employee/contract/promotion hooks, cancellation, repricing and stale-store rejection.
- Actual ORM checks covered FIFO sales, shortage-only rows, partial reconciliation, financial-first returns, LIFO credits, unpaid return limits and payment/retry guards. Concurrent isolated transactions covered two sales on the same stock and return versus reconciliation.
- Both existing modules installed/upgraded successfully in isolated database codex_distribution_final_20261222 before the final cleanup edits.
- After the user's instruction, no new test data or business transactions were created. Final edits received structural Python/XML, JavaScript syntax, PO-format and diff checks only; integration must be rerun before release.
- Historical Central expired-fallback and mixed financial/stock acknowledgement compatibility remains a deployment gate; Central code is unchanged.
- No production deployment, schema, ACL, dependency or hook changes, and no commit performed. Runtime addon packages contain no new test fixtures.
- Development artifacts: /tmp/pos-allocation-final/ and /tmp/pos-allocation-completion/.
