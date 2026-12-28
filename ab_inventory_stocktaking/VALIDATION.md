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

## Decimal aggregation correction — 2026-12-27

Read-only checks on local `branch19` reproduced float sums of
18.630000000000003 and 0.010000000000000009 from valid six-decimal movements.
Saved balances and ready projections now accumulate Decimal values before the
snapshot is serialized, preserving the existing strict quantity validator.

Four checks passed using the corrected Python code: the two affected batch
balances equal 18.63 and 0.01, all 12,682 expected groups load, and a public user
cannot access the catalog. The ORM checks ran under PostgreSQL READ ONLY and
rolled back, without saving counts, posting movements or contacting Central.
The harness and log are in `/tmp/stocktaking_precision_validation`.

Both unchanged Arabic catalogs pass `msgfmt --check-format`; no user-facing
strings, schema, dependencies or security definitions changed. No targeted
upgrade or end-to-end posting/delivery test was run for this correction. The
running user server was not restarted and still needs to reload the Python code.

## Stocktaking Officer role — 2026-12-28

Validated the final code on `codex_stocktaking_branch_20261226`, with only the
Branch addon path, HTTP/gevent options 5069/5072, workers=0 and cron threads=0.
Targeted module upgrades completed with exit status 0. The upgrade log confirms
Odoo removed the former Committee group through normal module data cleanup.
The existing Save-to-Store group XML ID is preserved as Stocktaking Officer.

23 focused ORM assertions passed, with zero failures on the final run. Checks
cover the single role, counting/posting authorization, denied ordinary and former
committee-only access on all four models, unassigned-store denial, draft creation
and saving without stock movements, and protection against direct state edits.
Fixtures and user memberships were loaded from external XML and rolled back.
The removed-group cleanup itself was verified by the targeted upgrade; the
former-member assertions use an internal user without the new Officer role.

An Odoo 19 POT export provided the new role's reference. Both Arabic catalogs
pass msgfmt --check-format; the role name resolves to مسؤول الجرد under both
ar and ar_001 at runtime. Existing msgids/translations are retained. Upgrades of
an existing database need the target module's translation overwrite to replace
the old translated group name. No schema, dependencies or hooks changed.

Harness: `/tmp/stocktaking_roles_test.py`; results:
`/tmp/stocktaking_roles_branch_results.json`. Logs:
`/tmp/stocktaking_roles_branch_final_upgrade.log` and
`/tmp/stocktaking_roles_branch_test.log`.
No active Branch database was upgraded, no PyCharm process was restarted and no
external service was contacted. No full posting/delivery or browser workflow was
rerun for this role-only change. Test ports are released.

## All enrolled stores and companies — 2026-12-28

The user approved removing per-user Inventory Stores restrictions, then separately
approved all-company stocktaking access with carrot. Branch enrollment remains
the posting boundary; requests to open every store on experimental instances
have not yet changed that boundary.

Targeted upgrade on codex_stocktaking_branch_20261226 completed with exit code 0,
using only the Branch addon path, HTTP/gevent options 5069/5072, workers=0 and
cron threads=0. 54 focused ORM assertions passed with zero failures on the final
run. Tests cover empty per-user store assignments, multiple enrolled stores,
all four stocktaking models' reads/searches, and draft creation/saving in a
company not assigned to or active for the operator. Unenrolled stores remain
denied on all four models and posting checks. Removed enrollment disappears
from the workspace and cannot be posted. Ordinary users remain denied. Arabic
role labels still resolve under ar and ar_001. Fixtures and records rolled back.

Harness: /tmp/stocktaking_all_scope_test.py. Results:
/tmp/stocktaking_all_scope_branch_results.json. Logs:
/tmp/stocktaking_all_scope_upgrade.log and /tmp/stocktaking_all_scope_test.log.
No user database was upgraded, no running Odoo process was restarted, and no
stock movement or integration request was posted. No browser or full delivery
cycle was rerun. No user-facing strings, schema, dependencies or hooks changed;
both Arabic catalogs pass msgfmt --check-format.

## All-store viewing and counting — 2026-12-28

The user explicitly approved with carrot opening all stores/Branches for viewing,
reading and counting while retaining owner-Branch posting. No fields or tables
were added. The screen keeps the existing store/session controls; its existing
posting buttons now use selected-store eligibility returned by the server.

Targeted upgrade of codex_stocktaking_branch_20261226 exited 0. Final external
ORM harness: /tmp/stocktaking_view_all_test.py. 64 assertions passed, zero failures.
Coverage includes listing a non-enrolled store, reading/searching all four
stocktaking models in that store, creating/saving its draft without inventory
movements, and all-company access. Direct Save to Store and Save All outside the
owner Branch fail; no movements are created. Posting eligibility is false for
that store and true for an enrolled one. Ordinary users remain denied. Fixtures
and records rolled back. Both Arabic role names still resolve at runtime.

Results: /tmp/stocktaking_view_all_branch_results.json. Logs:
/tmp/stocktaking_view_all_upgrade.log and /tmp/stocktaking_view_all_test.log.
HTTP/gevent options: 5069/5072; workers=0, cron threads=0. Python/XML parsing,
JavaScript node --check, both Arabic msgfmt checks and git diff --check pass.
No new source strings or dependencies were introduced. No user database was
upgraded or managed server restarted. No browser or real cross-Branch posting
was executed. The later request for full remote posting from this screen needs
a separate implementation; this check does not claim that behavior exists.

## Remote workflow implementation — 2026-12-28

This supersedes the earlier access-only implementation limit. The same screen
now routes remote reads/mutations through Central to the owning Branch, while
local stores retain their native ORM path.

Validation used codex_stocktaking_branch_20261226 with only this Branch addon
path, HTTP/gevent options 5069/5072, workers=0 and cron threads=0. Targeted final
upgrades exited 0. 59 focused remote ORM assertions passed, plus 64 native/access
regression assertions and 16 isolated JavaScript routing/recovery assertions.
Zero failures on the final runs. The ORM transport was mocked; actual native
stocktaking/ledger/queue logic and normal-user security were executed. Fixtures,
operations and movements were rolled back.

Coverage includes immediate and deferred 25→5→25, exact -12/-8 then +12/+8 on
original batches, Save All and duplicate delivery, stale document/session
revisions, store/company/UUID mismatches, service impersonation denial, private
field and cross-actor isolation, atomic queue creation, bounded retries, reload
of stored queue jobs without a private capability, changed destinations,
authoritative rejection versus unknown delivery, server recovery/acknowledgment
and source employee/target service audit. The source posts no remote stock.

JavaScript checks use the actual component methods with mocked services. They
verify foreign IDs never reach the source document ORM, local stores retain the
native path, existing buttons use target eligibility, pending UUIDs survive
recovery and browser-storage clearing, and storage keys separate actual users.
This is not a mounted-browser or real three-instance HTTPS test.

Both Arabic catalogs were merged from Odoo POT exports, retain existing terms,
and pass msgfmt --check-format. New role/error strings and acknowledgment field
labels were verified at runtime under ar and ar_001. Python/XML and JS syntax
checks pass. New table/groups are module-owned; no demo/tests, hooks, migrations,
cron, new runner or net new Odoo module dependency is shipped.

Harnesses/results/logs:
- /tmp/stocktaking_remote_branch_test.py and /tmp/stocktaking_remote_branch_results.json
- /tmp/stocktaking_view_all_test.py and /tmp/stocktaking_view_all_branch_results.json
- /tmp/stocktaking_remote_frontend_test.cjs and /tmp/stocktaking_remote_frontend_results.json
- /tmp/stocktaking_remote_branch_final_upgrade.log
- /tmp/stocktaking_remote_branch_test.log
- /tmp/stocktaking_remote_native_regression.log

No user database or remote server was upgraded, no managed process restarted,
and no real remote inventory was posted. Live TLS, credentials, ID parity,
cross-process contention and an actual source→Central→target pilot remain to
be verified after controlled deployment/configuration. Native Central mirroring
and sales/transfer full transactions were not rerun through live transports.

A temporary Odoo HTTP server on the dedicated Branch validation DB also served
/web/webclient/translations for ar and ar_001. Both returned 56 module messages,
including the new pending-request message with its Arabic value. This verifies
browser translation payload loading, not a mounted workspace or real remote
transport. The temporary server exited 0 and ports 5069/5072/5089/5092 were
verified released. Additional pure-protocol checks passed 11 cases per variant
for explicit zero/blank, six-decimal counts and invalid line IDs/quantities.

## Store selector UX — 2026-12-28

Scope: local `/opt/odoo19/worktrees/custom-addons-branch19`, branch `branch19`,
module `ab_inventory_stocktaking`. Existing unrelated uncommitted work retained.

- 15 focused JavaScript checks passed: Arabic/English multiword filtering,
  malformed storage, stale/duplicate IDs, database/user separation, five-store
  bound, reopening, save-before-switch ordering, invalid selection, refresh
  failure and blocked storage.
- 9 mounted Owl 2.8.2 checks passed in isolated headless Chrome: visible list,
  Arabic filtering, empty results, selection/filter reset, selected marking,
  recent buttons, persistence, recent-store switching and RTL direction.
  This harness uses the actual component/template, mocked ORM and a timer-based
  rendering scheduler for deterministic headless execution; it is not a live
  authenticated web-client test or a visual layout review.
- The existing remote frontend regression harness passed 16 checks.
- Targeted upgrade passed (exit 0) on existing isolated database
  `codex_stocktaking_branch_20261226`, explicit Branch addon path,
  `/tmp/stocktaking_roles_data`, ports 5069/5072, workers/cron disabled.
- Exported `/tmp/stocktaking_store_ux.pot` through Odoo 19 before appending the
  four new terms to both catalogs. Both pass `msgfmt --check-format`.
  Odoo's runtime web translation loader returns all four Arabic values for
  both ar and ar_001; the workspace action differs from en_US in each language.
- XML parsing, SCSS compilation and `git diff --check` passed. No schema,
  security, dependency or backend workflow changes were added for this UX task.

Evidence: `/tmp/stocktaking_store_ux_test.cjs`,
`/tmp/stocktaking_store_ux_browser_test.py`,
`/tmp/stocktaking_store_ux_browser_result.html`,
`/tmp/stocktaking_store_ux_upgrade.log`,
`/tmp/stocktaking_store_ux_i18n.py` and
`/tmp/stocktaking_store_ux_i18n.log`. The user's running service/database was
not upgraded or restarted. No temporary HTTP server was started.

### Collapsed store picker follow-up — 2026-12-28

The store list and recent choices now appear only when the picker is opened.
The closed field shows the current store. Selection, outside pointer events,
Escape and focus leaving the picker close it; keyboard Enter/ArrowDown can
open it. Recent-store storage and existing translations are retained.

- 15 mounted Owl/Chrome checks passed, including initial collapse, click to
  open, selected label, search, empty results, close after selection, recent
  choices, persistence, Escape, outside click, keyboard, focus-out and RTL.
  Harness: `/tmp/stocktaking_store_dropdown_browser_test.py`; same mocked ORM
  and deterministic scheduling limits as the preceding browser checks.
- Existing search/history checks: 15 passed. Remote regression: 16 passed.
- Targeted upgrade on `codex_stocktaking_branch_20261226` passed (exit 0),
  using the same isolated configuration and ports 5069/5072. Log:
  `/tmp/stocktaking_store_dropdown_upgrade.log`. The running Branch service
  was not upgraded or restarted.
- XML parsing, SCSS compilation, both `msgfmt --check-format` validations and
  `git diff --check` passed. No user-facing strings were added or changed.

## POS-style workspace redesign — 2026-12-28

Scope: local `/opt/odoo19/worktrees/custom-addons-branch19`, branch `branch19`.
Changed only this module's JS/XML/SCSS, both Arabic catalogs, changelog and this
validation record. The Sales POS source was read as a visual reference and was
not edited. Existing uncommitted backend/security/integration work was retained.

The screen now uses a dark POS-style header, a compact numbered document rail,
white context and workspace panels, teal actions, a search/table split, group
progress and a keyboard footer. The existing local saved layout still takes
precedence over the compact default. The store selector opens as an overlay;
selection history and its close/recovery behavior are retained. Progress counts
groups, not a sum of quantities across products/units. Blank counts remain
outstanding and explicit zero counts count as entered.

Executed checks:

- 24 mounted Owl checks passed at each of five exact viewport/locale pairs:
  en_US 1600px, ar_001 1600px, ar 1024px, en_US 768px and ar_001 375px:
  120 passed, zero failures. Chrome device-metrics emulation verifies actual
  innerWidth; the earlier CLI-only 375px request yielded 500px and is not used
  as the 375px evidence. Desktop RTL and actual 375px screenshots were inspected.
- Checks cover progress/blank/zero, draft/ready/posted controls, non-posting-role
  UI visibility, delivery retry, keyboard search/navigation, count edits, busy
  feedback/fieldset disabling, overlay/close, contained scrolling, narrow-screen
  stacking, accessible labels/icons, translated heading and empty workspace.
- Existing history/search method checks: 15 passed. Existing remote frontend
  recovery checks: 16 passed. The collapsed-picker mount harness also passed
  all 15 checks against the redesigned template.
- Targeted final upgrade passed, exit 0, on existing isolated database
  `codex_stocktaking_branch_20261226`; explicit Branch addon path,
  `/tmp/stocktaking_roles_data`, ports 5069/5072, workers/cron disabled.
- Final Odoo POT export precedes merging 14 new UI terms. Both preserved Arabic
  catalogs pass `msgfmt --check-format`, and every final exported source term
  has a nonempty entry. Keyboard key names are marked non-translatable.
- Temporary Odoo HTTP translation requests returned 200 and all 14 new terms
  with their correct Arabic values for ar and ar_001. That server was stopped;
  the harness verified ports 5069/5072 were released.
- XML parsing, actual Owl 2.8.2 template mounting, libsass compilation and
  `git diff --check` passed. No schema, dependencies, hooks, security or native
  stock workflows were changed for this redesign.

The mounted browser harness uses the actual component/template and locally
compiled CSS with Bootstrap/Font Awesome, mocked ORM fixtures and deterministic
render scheduling. It does not prove an authenticated full Odoo client session,
server-side authorization or real stock operations. The temporary test database
logs include missing attachment/filestore reads and existing dependency/config
translation warnings; registry upgrade and translation requests still completed.
No test attachment was recreated, no live stock was changed, and the user's
running database/service was neither upgraded nor restarted.

Evidence:
- `/tmp/stocktaking_pos_ui_browser.py`, `/tmp/stocktaking_pos_ui_cdp.py`
- `/tmp/stocktaking_pos_ui_final_results.json`
- `/tmp/stocktaking_pos_ui_final_<locale>_<width>.png` and matching `.html`
- `/tmp/stocktaking_pos_ui_final_upgrade.log`
- `/tmp/stocktaking_pos_ui.pot`
- `/tmp/stocktaking_pos_ui_http.py`, `/tmp/stocktaking_pos_ui_http.log`
- `/tmp/stocktaking_pos_ui_http_ar.json`, `/tmp/stocktaking_pos_ui_http_ar_001.json`

## Close control — 2026-12-28

Added the Close (×) button beside the existing window controls. Closing flushes
editable dirty drafts before invoking the same `ir.actions.act_window_close`
action used by POS and hiding the window. Busy operations disable Close. A save
or action error leaves the window visible. Closing does not clear pending remote
request storage or resubmit an uncertain remote draft; closed windows no longer
capture keyboard shortcuts. Posted documents are not edited by this control.

- 12 mounted close checks passed per locale/viewport pair across the same five
  exact viewport/locale combinations: 60 checks, zero failures. Covers translated
  label, busy disabling, failed save, preservation of edited counts, save-before-
  close order, DOM removal, shortcut release, remote identity retention/no
  resubmission, minimized close, action failure and posted close without a save.
- Existing populated workspace checks rerun: 24 per pair, 120 passed. Existing
  remote frontend recovery checks: 16 passed.
- Targeted upgrade passed, exit 0, using the same isolated database, explicit
  Branch addon path, data directory and ports 5069/5072.
- Odoo POT export supplied the Close entry. Both Arabic catalogs preserve
  existing entries and translate Close as إغلاق; both pass msgfmt. Temporary
  translation endpoints returned the value for ar and ar_001. That server
  stopped and ports 5069/5072 were checked released.
- XML parsing, Owl mounting and git diff whitespace checks passed. No schema,
  dependencies, security or stock workflow changes were introduced for Close.

Close harness: `/tmp/stocktaking_close_browser.py`; results:
`/tmp/stocktaking_close_ui_results.json`. It uses the real component/template
with mocked ORM/action services, so it verifies requested close action arguments
and component behavior rather than full web-client navigation. Upgrade log:
`/tmp/stocktaking_close_upgrade.log`; translation template:
`/tmp/stocktaking_close_ui.pot`; HTTP harness/log:
`/tmp/stocktaking_close_http.py`, `/tmp/stocktaking_close_http.log`.
The running user database/service was not upgraded or restarted.
