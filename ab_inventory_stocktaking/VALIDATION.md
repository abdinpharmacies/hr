# Local validation — Branch

Validated on 2026-12-26 in a dedicated local database:
`codex_stocktaking_branch_20261226`, using only this variant's addon path.
Fresh module install and targeted upgrades completed with exit status 0.
HTTP/gevent validation ports were 5089/5092;
workers and cron threads were disabled. The user's Odoo services were not stopped.

## Executed checks

- 24 ORM-backed business/access tests passed; 0 failures, 0 errors,
  0 skipped. Each test ran in a separate rolled-back transaction.
- Python parsing, XML parsing, JavaScript syntax (Branch) and both Arabic
  catalogs' `msgfmt --check-format` checks passed.
- Odoo 19 POT export supplied catalog references. Runtime action/menu names
  differ from en_US under both ar and ar_001.

- Immediate and deferred 25 → 5 → 25 restore the original 12/8/5 batches.
  Also covered partial recovery, explicit zero versus blank, exhausted groups,
  six-decimal quantities, recorded 1/12 conversion, excess overage, changed
  baselines, unrelated price groups, atomic rollback, preload, repeated group
  selection, recount proposal archival, roles/store access and immutable history.
- A reloaded queue job ran without relying on a serialized private capability.
  Outage, recovery ordering and retry exhaustion were checked with mocked
  transport; exhaustion leaves local stock committed and marks Needs Attention.
- Headless Chrome rendered the stocktaking workspace and exercised group
  search, blank counts, Save Draft, Mark Ready and deferred expected stock of 5.
- Headless Chrome verified Arabic workspace text and computed RTL direction.
  The running translation endpoint supplied the module's ar and ar_001 strings.
- Unchanged Transfer POS and Sales POS screens rendered in a browser smoke
  check with no JavaScript exceptions. This was not a full sale/transfer test.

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
