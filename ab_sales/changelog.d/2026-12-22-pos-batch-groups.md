1bcf80dd | hager yasser | 2026-12-22 | ab_sales/FIX: correct Bill Wizard timezone display and date filtering

- Corrected Bill Wizard timezone display and date filtering in the preceding module commit.

Files changed:
- ab_sales/changelog.d/2026-12-22-bill-wizard-timezone.md
- ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.js

Current changes before commit:

- Group POS stock choices by reference stock price and expiry, retaining current billed-price rules and filtering expired stock.
- Duplicate editable invoice lines with an empty quantity and independent group selection; preserve group selection across draft restoration, stock refresh and unit changes.
- Allocate within the selected group in ascending original Central source order, sharing available stock across invoice lines.
- Retain group evidence for zero/partial stock shortages and constrain reconciliation to that group. Preserve existing committed-submit retry guards and Central document payload keys.
- Add English/Arabic messages for group validation and duplication without schema, dependency, hook or security changes.

Files changed:
- ab_sales/models/ab_sales_line.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/record_sync.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-22-pos-batch-groups.md

Validation:
- Upgraded ab_sales successfully on isolated clone codex_batch_groups_20261222 using HTTP/gevent ports 5069/5072, workers=0, cron disabled and stop-after-init. No production database updated.
- Passed Odoo runtime aggregation, expiry, unpriced rules, empty-stock fallback and denied public-user creation checks.
- Passed actual allocator method scenarios with controlled inventory fixtures: original source ordering, 3+2 allocation, shared balance, constrained shortage, unit conversion, malformed/unknown group rejection, ambiguous legacy selection, zero-stock group retention, reconciliation, price tampering and committed-submit retry guards.
- Passed JavaScript method checks for Duplicate, blank quantity, equal-price/different-expiry alternatives, shared balances, unit conversion, draft JSON retention, missing-group retention and 1102 invoice arithmetic.
- Exported POT from Odoo 19; appended four messages in both Arabic catalogs and passed msgfmt --check-format. Verified translated actions in ar and ar_001 at runtime.
- Passed Python compilation, JavaScript syntax, XML parsing and git diff --check.
- Validation scripts/logs remain in /tmp: test_batch_ui.cjs, test_batch_allocation.py, batch_runtime.py, batch_languages.py and batch-*.log.
- Full browser checkout/return, concurrent transactions and live Central-outage/reconnect scenarios have not been exercised end to end. Allocation tests isolate local inventory; existing movement delivery and return workflows are retained.
- Database clone lacks original attachment files; module upgrade logged missing-filestore warnings but completed successfully.
- No production deployment or commit performed.
