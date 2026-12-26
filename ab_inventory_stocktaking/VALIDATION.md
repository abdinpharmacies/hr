# Local validation — Central

Validated on 2026-12-26 in a dedicated local database:
`codex_stocktaking_central_20261226`, using only this variant's addon path.
Fresh module install and targeted upgrades completed with exit status 0.
HTTP/gevent validation ports were 5069/5072;
workers and cron threads were disabled. The user's Odoo services were not stopped.

## Executed checks

- 8 ORM-backed business/access tests passed; 0 failures, 0 errors,
  0 skipped. Each test ran in a separate rolled-back transaction.
- Python parsing, XML parsing, JavaScript syntax (Branch) and both Arabic
  catalogs' `msgfmt --check-format` checks passed.
- Odoo 19 POT export supplied catalog references. Runtime action/menu names
  differ from en_US under both ar and ar_001.

- The receiver processed the exact envelopes exported by Branch tests, with the
  same shared store/product IDs and verified Central batch references. Exact
  quantities -12/-8 then +12/+8 were compared in both databases.
- Duplicate delivery posted once; changed replay, wrong store/company, invalid
  movement totals and a recovery to the wrong batch were rejected.
- Out-of-order recovery returned waiting_document and posted nothing.
- Reconciliation changed only review state/actor/time, with no second stock
  movement. The delivery account could not reconcile. Assigned-store rules
  denied access to headers, lines and allocations outside scope.

## Evidence and limits

The external development harness, logs, envelope snapshots and browser evidence
are retained locally under `/tmp/ab_stocktaking_validation`. They are excluded
from this runtime addon. No test fixtures, demo files, migrations, hooks or
generated caches belong in the production package.

No remote database, real Central HTTPS endpoint, production queue runner or live
store was used. Live identity parity, transport authentication, concurrent
process contention, full sale/transfer transactions and a one-store pilot still
require rollout verification. Deploy Central first, then its matching Branch
variant. Never copy one variant over the other.
