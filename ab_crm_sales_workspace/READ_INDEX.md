# Sales Chatter read-index rollout

Status: the refinement described below is implemented and locally upgraded on
`callcenter`. The operator restarted PyCharm after implementation. Process 1617275 started
at 11:27:53 Africa/Cairo and loaded its registry successfully on port 4092.
Post-restart HTTP and unauthenticated-access checks passed. Authenticated inbox
and timing comparisons below were performed in the validation registry, not
repeated in this restarted process.

The summary and change models are derived Odoo data. Authoritative messages,
operations, media, contacts and transport queues remain unchanged. Website extends
the same models with order/session identities. Summary writes and journal revisions
commit in the authoritative transaction; personal acknowledgements do not lock
summaries. Maintenance coalesces work per transaction and locks summaries in ID order.

## Baseline: 2026-12-02

One ordinary request of each kind, in the existing signed-in local employee session
on database `callcenter`, server port `4092`. SQL and periodic collectors were enabled
only for this sample, then disabled; the previous profiling configuration was restored.
The inbox contained 50 rows and another page; the selected Website order contained two
messages. These are collector-instrumented observations, not warmed medians or capacity
measurements.

| Request | SQL queries | Backend seconds |
| --- | ---: | ---: |
| Inbox | 751 | 1.005 |
| Open | 302 | 0.418 |
| Idle refresh | 319 | 0.377 |

Repeated stacks included `_workspace_scope -> _authorize` (47 repeated rule lookups
per family in the inbox), `_workspace_candidate_rows -> _website_target_data ->
_website_preference` (31 selected-order lookups per family), and
`_website_target_domain` legacy-event discovery (31 inbox, 10 open, 9 refresh).
The idle refresh still traversed the full detail and Website target builders.
No message bodies, credentials or contact details are included in this report.

## Upgrade and backfill

Coordinate the operator’s Callcenter PyCharm restart after the targeted upgrade.
Do not stop either user-managed process from an agent task. Use the verified config `/opt/odoo19/conf/callcenter19.conf`, addons
`/opt/odoo19/server/addons,/opt/odoo19/worktrees/callcenter19`, and database `callcenter`.
Check ports first. Upgrade only `ab_crm_sales_workspace,ab_crm_website,ab_crm_whatsapp_workspace`, with
`--stop-after-init --http-port=5069 --gevent-port=5072 --workers=0 --max-cron-threads=0`.
Inspect the configured validation log and exit status.

After loading the upgraded registry, use an administrative Odoo shell to call the
private `env['ab_crm_conversation'].sudo()._backfill_read_index(after_id=0, limit=100)`.
The first result includes `after_id` and the captured `upper_id`. Commit the batch,
retain both values, and pass `_backfill_read_index(after_id=progress['after_id'],
limit=100, upper_id=progress['upper_id'])` for every continuation while `has_more`
is true. Persist both bounds together only after commit; retain them for recovery.
New conversations above `upper_id` are maintained by normal write hooks.
Restarting from zero is idempotent with respect to target identity. Rebuilding advances
revisions intentionally. A concurrent transaction conflict must be retried in a fresh
transaction; do not reuse an aborted snapshot. Never enable reads until all batches
complete and ordinary old/new page comparisons agree.

## Feature switches

Internal `ir.config_parameter` keys are:

- `ab_chatter.v2.read.<company_id>.<provider>`
- `ab_chatter.v2.send.<company_id>.<provider>`

Providers are `telegram`, `whatsapp`, `website`; value `1` enables, `0` disables.
Conversation reads can be enabled independently by provider. The combined inbox
switches to indexed pagination only when all accessible providers are enabled, so
mixed ordering is never assembled from incompatible cursor formats. Send switches
must remain disabled until read/merge behavior has been verified for that channel.

Endpoints are `workspace_inbox_v2`, `workspace_open_v2`, `workspace_history_v2`,
`workspace_changes_v2`, `workspace_send_reply_v2`, and
`workspace_send_website_reply_v2`. The send wrappers preserve existing validation and
Website submission UUID handling. They do not retry submission on refresh failure.
The five-second reconciliation timer remains in place; bus, visibility and reconnect
signals request earlier refresh or bounded resynchronization. Responses merge before
advancing revision cursors. Invalid/expired cursors request resynchronization.

Changes retain seven days of journal entries through Odoo autovacuum and the
module-owned scheduled cleanup action. Each invocation selects at most 100 targets
in SQL and deletes at most 1,000 expired contiguous revisions per target. Remaining
work triggers an Odoo scheduled continuation. A retained revision or revision gap
stops that target’s prefix. The retention floor advances under the same row lock
and transaction as journal deletion; interrupted work is safe to retry. No global
sequence or timestamp is used as the committed change cursor.

## Rollback

Set the affected read/send switches to `0` and refresh the client. Keep the upgraded
code and summary maintenance active. Do not revert authoritative records or restore
an older transport queue. Keep the legacy endpoints until all three channels pass.

## Verification: 2026-12-02

- Targeted upgrades exited 0 and loaded the registry for Sales Chatter
  `19.0.1.44.13`, Website `19.0.1.18.11`, and WhatsApp Workspace `19.0.1.9.2`.
  Existing unrelated sales-schema/deprecation warnings remain; no new upgrade
  errors were observed. No Odoo test modules were installed or run.
- Dataset: 31 conversations, 332 messages, 56 derived summaries. The authorized
  employee sees 55 inbox targets. Backfill completed in one batch of at most 100
  conversations. A rollback-only repeat preserved the unique target count.
- Two actual inbox pages matched legacy identity, ordering, preview, closure and
  unread values. One open/idle refresh and one history page per provider matched;
  history message representations, including WhatsApp contact cards, matched.
- 21 named focused backend checks passed: 14 access/journal/cursor/closed-support
  checks, four status-only/lock/rollback/backfill checks, and three compact response
  checks. These used existing records; mutations were rolled back. The three compact
  response checks mocked submission and sent no external messages. Website
  submission identity was preserved.
- Browser checks passed for draft preservation through refresh, unchanged scroll
  position with 50 Telegram messages, unchanged message IDs, visibility-triggered
  bounded resynchronization, missing-cursor recovery, and expired-session rejection.
- Python/XML syntax, three changed JavaScript files, whitespace checks and both
  Arabic catalogs passed. Runtime `en_US`/`ar_001` field labels differ correctly.
  The Arabic chatter interface rendered without displayed errors.
- SQL and periodic collectors were disabled after each sample. Profile SQL values
  were redacted, retaining query counts, timings and call stacks. No credentials,
  contact details or message bodies are retained in this report.

Three serial instrumented samples per operation on the temporary local server:

| Operation | Query counts | Backend ms | Median ms |
| --- | --- | --- | ---: |
| Inbox | 111, 63, 63 | 203.0, 185.9, 235.3 | 203.0 |
| Telegram idle | 37, 30, 30 | 45.8, 34.6, 32.8 | 34.6 |
| WhatsApp idle | 37, 33, 33 | 98.8, 82.0, 42.0 | 82.0 |
| Website idle | 38, 38, 38 | 48.1, 46.3, 43.1 | 46.3 |

Profiler activation invalidates caches, affecting the first samples. Warmed inbox
and Telegram query targets passed. WhatsApp and Website exceeded the 30-query target
by 3 and 8 queries; their median time targets passed. Inbox median time passed.
A final correctness adjustment adds one batched incoming-channel-presence query to
inbox serialization. The following normal-server measurements include that adjustment.
No additional indexes were added without execution-plan evidence.

Three serial instrumented samples per operation after the operator restarted the
normal PyCharm server on port 4092:

| Operation | Query counts | Backend ms | Median ms |
| --- | --- | --- | ---: |
| Inbox | 318, 311, 311 | 511.0, 560.5, 481.8 | 511.0 |
| Telegram idle | 78, 78, 78 | 85.1, 94.2, 119.2 | 94.2 |
| WhatsApp idle | 87, 87, 87 | 138.4, 116.9, 103.9 | 116.9 |
| Website idle | 107, 107, 107 | 216.1, 124.9, 148.4 | 148.4 |

An additional background Website refresh (107 queries, 234.2 ms) was captured and
excluded from the three deliberately sampled requests. All nine sampled changes
responses retained their cursor without resynchronization. The inbox rendered with
no displayed errors; the configured log contained no ERROR/CRITICAL entry for this
process at verification. Temporary HTTP/gevent ports 5069/5072 were released.

The normal process uses `--dev=xml`. Odoo disables `ir.rule._compute_domain`
caching in this mode. Of 311 queries in one normal inbox sample, 234 read `ir_rule`;
56 of 107 queries in one Website refresh did likewise. This explains much of the
query-count difference from the temporary server. The user's settings were preserved.
All normal-server query targets were missed; inbox median also missed 500 ms.
Refresh medians passed 150 ms, although individual samples exceeded it. Relative to
the single original baseline, observed inbox queries fell from 751 to 311 warmed,
and Website idle queries from 319 to 107. These small instrumented samples establish
neither production latency nor capacity. Profiling was disabled and SQL values in
all final profile records were redacted after analysis.

Not observed live: simultaneous provider deliveries/edits/reactions/media completion,
real successful sends/retries, closed-order traffic (no existing closed order selected),
company/employee UI switching, network disconnection/reconnection, or a provider write
racing backfill. Target-lock exclusion and rollback were checked with separate database
cursors; these do not establish production concurrency or throughput. Legacy paths
remain available via the switches. No synthetic business records, QA modules or
load-test scripts were created, and no commit, push or remote deployment was performed.


## Approved refinement verification: 2026-12-02

Versions: Sales Chatter `19.0.1.44.14`, Website `19.0.1.18.12`, WhatsApp
Workspace `19.0.1.9.3`. Developer: Alhassan Hossny.

Message changes are grouped by conversation and target, including old/new Website
order/session keys and legacy event references. Receipt-only changes journal status
IDs without recalculating activity/preview. Content refreshes dependent quotes and
reactions; creation, movement, deletion attempts and ordering changes request activity
refreshes. Existing immutability guards still reject prohibited edits/deletions.
Target metadata is scoped; shared identity/account/alias changes keep broad rebuilds.
No Chatwoot behavior replaces an existing Odoo business rule.

Inbox authorization batches conversation reads and reuses request-local branch scope.
Website eligibility remains individually constrained by record-rule-filtered target
queries; selected target fields are preloaded. No cross-request permission cache,
new database index, frontend API change or transport change was introduced.

Validation uses existing business records, rollback-only mutations and temporary
journal rows for existing summaries. No synthetic business records or outbound
messages were created. Temporary probes remain outside addon runtime packages.

- Eleven focused assertions cover two-conversation isolation, per-conversation status
  IDs, Website receipt/content isolation, unchanged receipt activity/preview, fixed
  backfill bounds/idempotence, and public denial on both derived models.
- Six cleanup/Website assertions cover sibling-target metadata isolation, old/new
  target movement, 1,000-row deletion bounds, scheduled continuation, retained-prefix
  protection, and interruption recovery with atomic floor/deletion rollback.
- Four lock/alias assertions cover concurrent writer exclusion, no partially visible
  revision after rollback, alias/canonical invalidation, and queued-live-write/backfill
  coalescing. This is not a real provider delivery racing a committed backfill.
- All 57 authorized inbox rows across pages matched legacy identities, ordering,
  previews, closure and unread values. Existing history and stale/foreign-employee
  cursor regressions passed: 14 additional named assertions, including direct
  mutation denial, journal serialization, foreign-employee/stale cursor recovery
  for all providers, and closed-support eligibility. All three provider history
  message representations matched. Total: 35 named assertions across the probes.
- Cleanup used 1,002 temporary derived journal entries on an existing target, all
  rolled back. The database has fewer than 100 targets, so the SQL 100-target cap
  was reviewed but not exercised with more than 100 eligible targets.
- The cleanup label was exported in the POT, translated in both Arabic catalogs,
  and verified with differing `en_US` / `ar_001` runtime action names.

Before/after profiling uses the saved pre-edit methods and final methods in a fresh
local Odoo shell. Three samples follow one warmup; ORM field caches are invalidated
between samples. Real session lookup and eligibility run with an existing employee
session and a temporary token hash that is rolled back. One concurrent session-write
serialization failure was discarded and retried in a fresh transaction. These are
backend method measurements, excluding HTTP/browser/network time. Receipt numbers
measure queue plus index flush, excluding provider transport and full receipt ingest.
No persistent profiler was enabled and no message content or token was retained.

| Mode / operation | Before queries | After queries | Before median ms | After median ms |
| --- | ---: | ---: | ---: | ---: |
| Normal cache / inbox | 64 | 62 | 135.52 | 133.31 |
| Normal cache / Telegram idle | 29 | 29 | 27.41 | 31.73 |
| Normal cache / WhatsApp idle | 32 | 32 | 40.72 | 38.78 |
| Normal cache / Website idle | 37 | 37 | 37.98 | 41.96 |
| Normal cache / receipt index | 39 | 15 | 35.41 | 9.35 |
| dev=xml / inbox | 312 | 264 | 422.90 | 354.87 |
| dev=xml / Telegram idle | 77 | 77 | 69.99 | 77.88 |
| dev=xml / WhatsApp idle | 86 | 86 | 90.79 | 86.33 |
| dev=xml / Website idle | 106 | 106 | 113.22 | 112.71 |
| dev=xml / receipt index | 39 | 15 | 38.89 | 10.55 |

Normal-cache inbox passes 100 queries / 500 ms; Telegram idle passes 30 queries /
150 ms. WhatsApp and Website idle miss the query target by 2 and 7, respectively.
All dev=xml query targets still miss. All measured medians pass the time targets;
these small samples establish neither production latency nor capacity.

Not observed live in this refinement: real sends/retries, provider edits/reactions,
message deletion (normally prohibited), provider deliveries racing committed backfill,
restricted-employee/branch switching in the browser, draft/scroll behavior, or the
updated code in the existing PyCharm process. Those UI/send paths were unchanged.
No commit, push, remote deployment, PyCharm restart or production backfill was run.

Final targeted upgrade exited 0 with all three final versions and no ERROR/CRITICAL
entries in `/tmp/chatter-refinement-upgrade-final.log`. Existing unrelated missing
model/not-null/deprecation warnings remain. No installed Odoo test modules ran;
the counts above are explicit rollback-probe assertions, not Odoo runner counts.
All 44 Python files in the three addons parsed; XML, manifest data paths/developer
metadata, both changed Arabic catalogs, and `git diff --check` passed. No test-only
files were added to runtime addon packages. No temporary HTTP server was started;
ports 5069/5072 were free at final verification.


### Operator restart confirmation

After the operator reported restarting, process 1617275 was verified using
`/opt/odoo19/conf/callcenter19.conf`, database `callcenter`, port 4092 and `--dev=xml`.
Its registry loaded successfully at 09:28:03 UTC. The login endpoint returned HTTP
200; unauthenticated `workspace_inbox_v2` returned `SessionExpiredException` as
expected. No ERROR/CRITICAL entry for this process appeared in the inspected
startup/recent log window. Ports 5069/5072 remained free. The available browser
had no authenticated Odoo tab, so authenticated UI, draft/scroll and timing checks
were not repeated after restart. This confirmation supersedes the operator-restart
pending note in the earlier implementation verification.
