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

## All-store and all-company review — 2026-12-28

Validated on `codex_stocktaking_central_20261226`, with only the Central addon
path, HTTP/gevent options 5089/5092, workers=0 and cron threads=0. The targeted
ab_inventory_stocktaking upgrade completed with exit status 0.

25 focused ORM assertions passed, with zero failures on the final run. A normal
reviewer belonging only to the main company read/searched a document, line and
allocation in another company, including their displayed relations, then
reconciled the document. Reviewer/time/state were recorded without creating a
stock movement; a repeated reconciliation also created no movement. Tests deny
ordinary users' access to all three models, reconciliation by delivery accounts
with or without the reviewer role, direct state writes, raw envelope access and
history deletion. The per-user assignment API is no longer present.

External XML fixtures and ORM records were rolled back. Harness:
`/tmp/stocktaking_roles_test.py`; results:
`/tmp/stocktaking_roles_central_results.json`. Logs:
`/tmp/stocktaking_roles_central_upgrade.log` and
`/tmp/stocktaking_roles_central_test.log`.

No new user-facing strings were introduced; both existing Arabic catalogs pass
msgfmt --check-format. No schema, dependencies or hooks changed. The previously
documented assigned-store isolation is superseded for this reviewer role only;
Branch delivery enrollment/scope checks remain unchanged.
No active Central database was upgraded, no PyCharm process was restarted and
no external service was contacted. No full delivery or browser workflow was
rerun for this permission-only change. Test ports are released.

## Remote gateway implementation — 2026-12-28

Targeted final upgrade of codex_stocktaking_central_20261226 exited 0 with only
the Central addon path, HTTP/gevent options 5089/5092, workers=0 and cron threads=0.
30 focused gateway assertions passed with zero failures. They exercise normal
users and actual enrollment/store scope, with mocked downstream HTTP. Coverage:
encrypted keys, HTTPS-only destinations, source role/origin/serial validation,
unique owner selection, fixed receiver and target/Central UUID binding, unchanged
forwarded body, changed-route rejection, ambiguous owners, lost/invalid replies,
HTTP errors remaining pending, recorded target rejection and no gateway inventory
movements. New role/error strings differ from English under ar and ar_001.

POT-based merges and four-catalog msgfmt checks preserve existing translations.
Python/XML syntax and manifest load order pass. The gateway adds no table, hooks,
migrations, cron or runner. Its technical group stays separate from Reconciler.
The originally proposed ab_odoo_connect dependency was unnecessary and omitted;
the manifest declares the used requests/cryptography Python requirements.

Harness/results: /tmp/stocktaking_remote_central_test.py and
/tmp/stocktaking_remote_central_results.json. Logs:
/tmp/stocktaking_remote_central_final_upgrade.log and
/tmp/stocktaking_remote_central_test.log.
No live destination, real API key or remote stock was used; actual TLS/credential
provisioning, cross-process traffic and a live pilot remain unverified. No user
database or remote server was upgraded and no managed process was restarted.


## Browser-local drafts protocol — 2026-12-29

Source scope: local `/opt/odoo19/worktrees/custom-addons-dev-migrate19`,
`dev-migrate19`, Central `ab_inventory_stocktaking` variant. The shared protocol
was byte-identical to Branch before this change. Add `browser_snapshot` to the
read allowlist and `commit_browser` to the write allowlist, with identical strict
validation on both variants. The gateway retains its existing authenticated
source, destination, company/store and request-identity checks. No controller,
model field, role, ACL, rule, hook or dependency changed.

17 protocol assertions passed against the shared validator: accepted read,
partial upload and prepared zero-count post; rejected extra keys, malformed
owner/identities, invalid types/revisions, empty sessions, posted client states,
negative quantities, boolean IDs, duplicate groups and an unprepared post.
Central/Branch protocol parity and Python syntax are required final checks.
The internal ValueErrors still become the existing translated gateway error;
no user-facing source string or Arabic entry changed in Central.

No Central database upgrade, user service restart, credential provisioning,
external database access or deployment was performed for this source-only
compatibility change. New Branch browser requests require this protocol on
Central and the new native handler on their owning Branch. Existing wire schema
and remote identity/result storage remain in use. A live HTTPS multi-instance
browser run is not established by the pure protocol assertions.
Harness: `/tmp/stocktaking_browser_protocol_test.py`.
