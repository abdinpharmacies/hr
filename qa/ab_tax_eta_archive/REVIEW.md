# ETA archive review — 2 December 2026

Current implementation: **19.0.1.1.6**. The earlier review below describes prior
versions; this section supersedes its scheduling and completeness claims.

## Confirmed paths and fixes

| Stage | Eligibility / selection / completion | Blocking and recovery |
|---|---|---|
| Authentication | Active connection, configured ERP or POS credentials; cached token until expiry; one 401 refresh | Safe HTTP codes/errors retained; persistent 401 is an error, never empty results. No credentials used in QA. |
| Retrieval | Daily tasks from configured start; globally oldest last-attempt first; one page per task per turn | Previously ID-first configurations/newest-first dates and a per-task while loop could consume the whole slice. Deferred tasks are excluded until due; failed tasks retry after five minutes. Recent completed submission days reconcile daily; older invoice days become eligible after 30 days. |
| Persistence | API page and continuation checkpoint share one savepoint; native commit follows the savepoint | Interrupted pages roll back together. Unique constraints retain idempotency. Advisory locks and row locks protect cron/manual overlaps. Retry time is rechecked after acquiring the row lock. |
| Historical packages | One lifecycle/import step per task; preparing waits five minutes; available downloads and imports in batches of 200 | Progress comparison now includes status-check timestamps, imported flags, renewal history and retry dates. Confirmed expiry can renew twice; failed/missing packages remain visible. ZIP size/decompression limits remain; streaming also checks the slice deadline. New downloads deduplicate identical UUIDs, reject conflicts; final retrieval counts stored unique rows rather than import offsets. |
| Details | Separate invoice/receipt locks; connection/date rotation; least-attempted rows first within each scope | Newest rows could repeatedly win when an 80-row selection outlived the slice. Errors stay pending with five-minute retries; no file can become complete with missing details. Summary changes invalidate normalized details and queue both affected dates. Original new detail responses are retained separately; supplied mismatched UUIDs and invalid/nonfinite numbers are rejected. |
| Generation | Each of the four categories evaluated independently; requested dates plus one historical scan day per connection | Requested work previously could consume the scan budget, and the first configuration could scan indefinitely. Part of the slice is reserved for scanning. Queuing invalidates the timestamp shortcut so same-second/same-count changes reach the existing content fingerprint. Waiting files identify their first unresolved submission day and retry. |
| Delivery | Latest revision only, nonempty/current file, configured delivery start, issue date at least four days old; global oldest-updated work first | Stale source detection now queues generation explicitly instead of only waking a job whose candidate domain excluded that file. Failure writes a retry date; Telegram 429 retains long retry_after. Other categories can deliver while one fails. |
| Dashboard | Issue-date financial amounts retain currency separation; latest category revision counters | Obsolete sent revisions previously inflated current delivery counts. Partial retrievals with errors now contribute to the error indicator. Reader readiness uses a protected-field presence aggregate restricted by the caller's visible-record subquery; JSON contents are never returned. Raw fields retain their access groups. No day-level delivered flag is inferred from one file. |

## Daily contract and coverage

The reported `page=2 saved=100` count-change error exposed a receipt recovery
gap: subsequent retries compared the same page against the same obsolete total,
so a changed upstream result could keep a submission day incomplete indefinitely.
Version 1.1.5 replaces only that inconsistent window with two contiguous child
windows, replayed from their first pages using the existing unique-UUID upserts.
The same recovery applies to overlapping UUIDs, impossible/empty later pages,
and documented no-results responses after page one. Prior saved rows, completed
coverage and other queued windows are retained. Parent page/count/total metadata
stays in the pending checkpoint for diagnosis; UUID payloads are not duplicated
at each split depth. Completion still requires all child windows to finish.
At the smallest supported millisecond, inconsistency retains its checkpoint and
a visible retryable error instead of splitting forever or claiming empty data.

The receipt search response documents both `metadata.totalPages` and
`metadata.totalCount`. The pager now records both, checks that the accumulated
count agrees with the declared final page, and repartitions an inconsistent range
instead of requesting a known page beyond the end or marking a short final page
complete. Existing checkpoints that have totalCount but predate totalPages infer
their last page only for multi-page results. For very old page-31 checkpoints with
neither total field, a late-page HTTP 400 near the configurable 3,000-result cap
also triggers a bounded split; its sanitized endpoint, error code and correlation
ID remain in last_error. Other HTTP 400 failures remain visible without splitting.
Mocked regressions cover legacy page 31, the declared short final page, preserving
saved rows, and completing both child ranges.

This uses the SDK's existing date filters and numeric pagination; no snapshot
token, new endpoint or stable-total guarantee is assumed. The standard cron
queue recovers existing failed sent-receipt tasks, including the last 15 days,
after deployment. No bulk checkpoint/date reset is required. These local tests
do not establish the actual completion or totals of the production archive.

The categories are received invoices, sent invoices, sent receipts and received
receipts. Generate/send one file per **nonempty, complete** category. A confirmed
empty category remains an explicit No records entry without an empty upload.
Retrieval Pending/Partial/Error, next_attempt_at, generation state/error/retry,
detail pending/error counts, and Telegram success/error/retry identify the stage
and next action without another monitoring model.

Issue date and submission date differ. Before delivery, coverage must include the
issue day through day+3, limited to currently fully eligible submission days. If
known rows arrived later, coverage extends through their submission day so a
partial late import cannot be sent as a complete correction. `checked_through`
records that boundary, including empty/reused files. A day D is eligible for
automatic delivery on Cairo date D+4, subject to the unchanged safety cutoff,
configured starts and actual completion; it is not a guaranteed delivery hour.

This is a bounded coverage snapshot. It cannot prove permanent issue-date
completeness. Newly discovered late submissions queue their original issue date
and produce corrections. The existing recent reconciliation window is 14 days;
older invoice days are revisited after 30 days. Already imported historical
receipt packages are retained snapshots, not live status queries: old receipt
status changes outside the recent window are not guaranteed to be rediscovered.
The package SDK describes UTC date ranges without explicitly documenting their
issue/submission basis; retained received-timestamp validation deliberately fails
on incompatible results rather than accepting unproven coverage.

## Upgrade and existing data

No destructive repair or checkpoint reset is needed. Upgrade adds the original
detail-response columns and Telegram retry column. Existing archives, package
IDs/payloads/offsets, sent revisions and starts are retained. Original responses
cannot be reconstructed retrospectively without refetching; old populated
details whose staleness predates this version are not blindly cleared en masse.
Pending/error retrievals and details resume automatically, generation scans older
dates, and eligible missing deliveries catch up. Disabled cron jobs, rejected
credentials, failed/missing remote packages and renewal-limit errors still need
their reported cause resolved. Dates before the configured delivery start remain
outside automatic delivery, as before.

The `detail_state` field stays nonstored. Version 1.1.3 incorrectly made it stored;
the supplied production traceback shows its upgrade backfill exhausting memory
while fetching large detail_json values. Version 1.1.4 removes that backfill.
Badge computation searches only IDs, and depends on write_date to avoid Odoo
automatically prefetching JSON dependencies before the compute. Same-second
writes still invalidate its cache. No archive payload or checkpoint is reset,
and no existing detail_state database column needs manual deletion.

For the failed Linux production upgrade, deploy the hotfix, stop the applicable
Odoo workers and run the targeted upgrade with the deployment's Python/config:

```sh
<odoo-python> /opt/odoo19/odoo/odoo-bin -c <config> -d <database> \
  -u ab_tax_eta_archive --stop-after-init --no-http --max-cron-threads=0
```

Start the workers again afterward. Reloading the browser alone cannot replace
the old Python field declarations in running workers. This command was not run
on production; only isolated databases were upgraded locally.

The six existing cron code expressions remain valid. `noupdate="1"` schedules and
operator intervals are intentionally preserved; no cron XML change or migration
is required. The preservation fixture includes a seven-minute interval.

Stop/restart the appropriate workers around deployment and run only a targeted
upgrade. The discovered Windows development invocation is:

```powershell
python qa/ab_tax_eta_archive/odoo_runner.py D:/programing/Odoo_projects/Versions/19.0 server `
  -c D:/programing/Odoo_projects/Versions/19.0/debian/odoo.conf `
  -d <target_database> -u ab_tax_eta_archive --stop-after-init --no-http --max-cron-threads=0
```

Use a normal working Odoo Python environment and the deployment's own config on
the server. No production upgrade or live ETA/Telegram request was performed.

## Operational limits

- Telegram has no supported idempotency key for sendDocument. A timeout or a DB
  failure after remote acceptance can cause a duplicate on retry. Success fields
  and message ID prevent ordinary repeats, not this ambiguity. Delivery provides
  retryable at-least-once attempts, not exactly-once delivery.
- Package POSTs use one attempt per step to avoid immediate duplicate creation
  after an ambiguous outcome. If ETA accepts a request but its response is lost,
  a later retry can still create another remote package; local UUID constraints
  prevent duplicate archive rows. Automatic remote request reconciliation is not
  implemented, and no undocumented idempotency header is sent.
- ZIP limits are 50 MiB compressed/200 MiB expanded. JSON is still materialized;
  Python object/serialization overhead exceeds those byte limits. A large-scale
  memory/throughput soak and distributed multi-worker stress were not executed.
- No live ETA contract/permission/throughput check was performed. Official SDK
  pages checked: [invoice search](https://sdk.invoicing.eta.gov.eg/einvoicingapi/16-search-documents/),
  [receipt search](https://sdk.invoicing.eta.gov.eg/ereceiptapi/07-search-receipts/),
  [package request](https://sdk.invoicing.eta.gov.eg/ereceiptapi/11-request-receipt-package/),
  [package status](https://sdk.preprod.invoicing.eta.gov.eg/ereceiptapi/12-get-package-requests/),
  [raw receipt](https://sdk.invoicing.eta.gov.eg/ereceiptapi/04-get-receipt/), and
  [callback](https://sdk.invoicing.eta.gov.eg/ereceiptapi/14-receive-download-package-notifications/).
- GNU msgfmt is unavailable locally. Both PO files use Odoo-exported references
  and pass Babel format checks; GNU `msgfmt --check-format` still needs execution
  in the deployment toolchain.

## Validation — final code

- `eta_review_20261125`: **74/74 passed**, including Arabic runtime labels,
  Reader dashboard access and denied secret reads/manual writes. web_progress
  is installed here, proving coexistence.
- `eta_review_clean_20261202`: **73 passed, one skipped** (Arabic language is not
  installed). web_progress is absent, asserted by the suite. A dedicated addon
  path exposes only this module and standard Odoo addons; using the full custom
  addon path instead would auto-install web_progress because its own manifest
  has `auto_install=True`. No shared addon was edited or uninstalled.
- Fresh install and targeted upgrade succeeded. Upgrade snapshot preserved IDs,
  raw/normalized data, checkpoint, diagnostics, sent file and custom schedule.
- Hotfix `upgrade_memory_check.py` ran the actual immediate-upgrade path with
  detail-state compute methods guarded to fail if invoked; it passed without
  a state backfill. Large-payload badge/dashboard tests fail on any JSON fetch,
  and regression tests cover caller record rules and same-second invalidation.
  This proves avoidance of the supplied failure path, not a production-scale
  memory benchmark. No new UI strings were added by this hotfix.
- Real `method_direct_trigger()` transaction checks passed: page-one data is
  visible from a second transaction after page-two failure, then resumes; the
  receipt-detail cron bypasses newer invoices, produces a nonempty workbook,
  avoids completed-detail refetches and schedules a future 429 retry.
- Cases include four deliveries; three plus explicit empty; temporary category
  failure and catch-up; two connections/two dates/both directions under an
  unfinished backlog; repeated detail failures; invoice/receipt pagination,
  duplicate pages/tokens, interruption/restart; cutoff/Cairo DST/splits; late
  issue dates and changed details; 401/persistent 401/429/HTTP-date/timeout;
  preparing/expired/corrupt/duplicate packages; manual/cron exclusion; unchanged
  row count with new revision; long Telegram cooldown and independent delivery;
  financial NaN/invalid-value rejection and formula escaping.
- Fifteen sent-receipt days with existing page-two checkpoints (100 saved rows,
  old total 200, new total 201) each finish with 201 unique rows after bounded
  window repartition. Separate tests preserve unaffected windows/coverage and
  fail safely when a single-millisecond window remains inconsistent.
- Python AST/XML parsing, Babel PO format checks and `git diff --check` passed.
  Tests remain outside the runtime addon; HTTP is mocked and unmocked outbound
  requests fail tests. Logs/POT/filestores/junctions are ignored QA artifacts.

## Prior review — 25 November 2026

Implemented version: **19.0.1.1.2**. Local source and running validation registry: **Odoo 19.0**.
Only the dedicated `eta_review_20261125` database was installed/upgraded. No live ETA,
Telegram, production archive, inventory, or external database writes were performed.
Tests live outside the production addon to keep its package runtime-only.

## Follow-up: Nov 22 sent receipts stuck at Details incomplete

The supplied file has no generated content yet. Its old Record Count is the exported-file
count, not the archived-receipt count. Generation waits for missing UUID details.

Confirmed queue causes: the detail selector chose one newest document type globally,
allowing newer invoice work to keep receipt jobs from fetching anything. Within a stream,
newest-first selection also delayed older dates. Manual actions did not wake scheduled
jobs outside cron context. Stopped slices left web_progress cards ongoing, so several
past slices could appear to be concurrent receipt workers.

Version 19.0.1.1.2 changes:

- Invoice and receipt queues run independently with one advisory lock per stream. Manual
  and scheduled receipt fetches share the receipt lock; API budgets still share credential
  owners and preserve the existing request pacing. Dates/connections rotate between slices.
- Fetch Missing Details targets the selected connection, issue date and direction for at
  most one 25-second slice. It can retry failed rows explicitly, while provider cooldowns
  continue to apply. It generates the file only when all required details are ready.
- Completed manual work wakes the relevant jobs. Throttled requests receive a future
  trigger after the provider cooldown; the current trigger does not suppress that retry.
- The file form/list reports Archived Documents, Details Ready, Details Pending and Detail
  Errors. Last Detail Error explains failed requests. Exported Rows remains the file count.
  Last batch row count, duration and rows/minute are observations of that batch, not a
  prediction of sustained production throughput. Scheduler enabled/last/next times include
  queued triggers and make disabled jobs visible.
- Background detail slices no longer emit interactive progress-card percentages. Queue
  counts and timestamps represent their progress; refresh the browser after deploying to
  clear old cached cards. Shared web_progress code/templates are unchanged.

Validation: 48 integration tests passed. A real `method_direct_trigger()` receipt-detail
job processed a Nov-22-style older receipt despite newer pending invoices, then the actual
file job generated a nonempty workbook. A second detail run did not refetch completed data.
A provider 429 scheduled the next attempt after its 120-second Retry-After. HTTP is mocked;
these results do not confirm production credentials, provider responses or throughput.
The standalone `detail_cron_check.py` reproduces that committed scheduler path.

Deployment: stop/restart all Odoo workers around the targeted module upgrade because lock
ownership and Python queue logic changed. Pulling code alone does not reload Python in
running workers. Open the Nov 22 Receipts sent record and use Fetch Missing Details; inspect
pending/error counts and Last Detail Error. If Detail Job Enabled is false, enable the
existing ETA: Fetch Receipt UUID Details job in Scheduled Actions. If enabled but its next
run remains overdue without new batches, inspect the production cron workers, database
filter and server logs; this coding environment cannot verify those server settings.

## Follow-up: package 205882 HTTP 400 and Done files without data

The supplied correlation ID does not identify ETA's reason for the 400. No live response
body or affected workbook/date was available. The following local faults were confirmed
and repaired; successful production recovery still requires retrying the affected operation.

- The HTTP wrapper accepted `raw_response=True` but never returned a raw response. Successful
  ZIP downloads and empty 204 responses went through JSON parsing. It now returns the stream,
  and binary downloads explicitly request `application/octet-stream`, including after refresh.
- Flat HTTP error codes/targets were discarded; nested errors were reduced to code alone.
  Safe codes, parameter targets and correlation IDs now remain available without response bodies.
- Package readiness is checked through the documented, paginated
  [request-status API](https://sdk.invoicing.eta.gov.eg/ereceiptapi/12-get-package-requests/).
  Each status page is resumable. Preparing requests wait; failed/missing requests show explicit
  errors and retain their ID. Confirmed expired requests retain history and can renew at most twice.
  A download 400/404 rechecks status; a package still reported available preserves the original error.
- Ready file dates previously waited behind `file_scan_date`. Retrieval/detail completion now
  nominates the affected issue dates, and existing waiting/unverified files are considered first.
  Failed builds retry after five minutes; blocked prerequisites are revisited hourly or immediately
  when new retrieval/details nominate them. The ordinary historical sweep remains available.
- Cache reuse trusted metadata, without checking actual workbook rows. Existing header-only or
  invalid files can therefore appear ready. Reuse/delivery now checks the actual document-ID rows
  and content digest; new files are checked before being marked generated. Valid sent files are
  verified without changing bytes or adding a revision. A repaired sent file becomes a correction.
- Daily Files now offers **Generate Files** for a targeted retry and **File Rows** after content
  verification. An archived count of zero still means no records for that issue date; retrieval
  Done alone is not evidence that there should be rows in every issue-date file.

Validation: **38 integration tests passed in 4.951 seconds** (excluding Odoo startup).
Regression coverage includes real HTTP-wrapper ZIP/204 handling, package status
pagination and failures, expiry renewal limits, priority generation, actual XLSX UUID/VAT values,
header-only/styled-blank-row repair without a new data event, valid sent-file reuse, and Arabic
runtime labels. The earlier tests mocked the download helper and missed the raw-response bug.
After deployment, upgrade only `ab_tax_eta_archive`, restart Odoo, retry the affected retrieval,
and use Generate Files for the affected date. Inspect package Remote Status/Error and File Rows.
No existing package IDs, archived documents or sent files need to be deleted.

## Findings and changes

| Issue | Observed cause | Implementation |
|---|---|---|
| Premature Done | Receipt retry and detail-slice progress explicitly reached 100% even when work remained. Package rows became Done after download and during partial imports. Invoice pages were buffered until completion. | Removed forced completion; persistent Pending / Partial / Error / Done retrieval states; page writes and their checkpoint share a savepoint; completion timestamp only after the entire eligible day finishes. Package states distinguish ready, importing, and fully imported. UUID details and file readiness remain separate from summary retrieval. |
| Current-day retrieval | Cron created today's operations and retrieval explicitly permitted incremental current-day work. No safety delay existed. | Per-connection Safety Delay Hours defaults to 12. UTC cutoff is `min(Cairo midnight today, now UTC - delay)`. Manual and scheduled retrieval share this check. A partially eligible yesterday remains Partial and resumes when the cutoff advances. File readiness also checks the complete day against this cutoff. |
| Slow retrieval | Receipt processing probed every hour before paging; invoice search restarted/split after 20 pages; page buffering and whole-attempt rollback repeated successful work. Receipt submission/issue filtering had diverged from historical package validation. | Fetch one page per step, save the cursor/page and split-window queue, batch-create new rows, avoid unchanged summary writes, and remove redundant receipt probes and the artificial invoice page cap. Add `(config_id, direction, received_at)` indexes. Retain existing pending-detail indexes and token cache; reuse sessions for searches, authentication and package downloads. Receipt retrieval consistently uses submission dates; exports retain issue dates, including late submissions. |
| Frequent/overlapping jobs | All six jobs had one-minute defaults. Existing task locks protected details/generation/delivery, but retrieval depended on transaction row locks and lacked a queue-wide guard. | Five-minute adjustable defaults under `noupdate`; retrieval queue and operation advisory locks plus existing row locks; retain other task locks. A separate cursor owns each advisory lock across business commits. Search calls sharing credentials also share an API lock. No persistent stale-lock flag requires clearing after connection loss. |
| Receipts older than 29 days | Historical package support existed but was disabled, so older dates were silently skipped. Existing package splitting left subsecond gaps, and `dateTo` was extended almost a second beyond its saved boundary. | Enable historical packages; requests are split into daily operations and adaptively split again at the result limit. Recent receipt pages checkpoint independently; historical package IDs, windows, payloads and 200-row import offsets persist. Correct contiguous boundaries, complete fractional-second upper bounds, and reject invalid/out-of-window data. Polling 204 waits five minutes; long Retry-After values defer the operation. |
| Missing files | The latest code already iterated categories independently; there was no universal 'one file means day complete' shortcut to remove. However, empty/waiting/failed cases were only skipped or logged, and premature retrieval/progress indications made readiness misleading. | Persist each category independently as Retrieval incomplete, Details incomplete, No records, File generation failed, or File generated. Keep generation scanning every date/category; retry missing or failed files; reuse unchanged files; retain sent revisions. A day-completion predicate requires all four categories to be current files or confirmed empty. |
| Missing icon | No module application icon or menu registration existed. | Added a 256px document/shield icon in `static/description/icon.png` and registered the root menu's Odoo `web_icon`. |

`error_message` shows the current problem; `last_error` retains the last diagnostic after
recovery. Logs identify connection, type, direction, date/window, page, counts, duration
and exception type without logging tokens or tax payloads. HTTP diagnostics retain status,
endpoint, error code and correlation ID rather than copying server response bodies.

Existing UUID uniqueness constraints, documents, package payloads, sent files and revisions
are retained. A failed page rolls back with its checkpoint; preceding committed pages survive.
Old receipt checkpoints explicitly based on submission dates can resume. Old **issue-date**
checkpoints and segments remain saved, but their day is reconciled from the start because
they cannot safely represent the new submission-date coverage. Upserts make that replay safe.

## Official API contracts checked

- [Invoice search](https://sdk.invoicing.eta.gov.eg/einvoicingapi/16-search-documents/):
  continuation tokens, `EndofResultSet`, default 30-day filter difference, no overall document
  count limit. This endpoint's own page says one request every two seconds; the implementation
  conservatively spaces search calls by 2.1 seconds despite the less restrictive governance table.
- [Receipt search](https://sdk.invoicing.eta.gov.eg/ereceiptapi/07-search-receipts/): separate
  issue/submission filters, numeric pages and total counts, configurable page size, default
  one-month recent availability and configurable 3,000-result cap. Splitting a date range alone
  does not recover history outside that availability period.
- [Receipt package request](https://sdk.invoicing.eta.gov.eg/ereceiptapi/11-request-receipt-package/)
  and [download](https://sdk.invoicing.eta.gov.eg/ereceiptapi/13-get-receipt-package/): asynchronous
  historical extraction, adaptive narrowing when the result limit is exceeded, full JSON ZIP
  import and HTTP 204 while preparation is incomplete.
- [Raw receipts](https://sdk.invoicing.eta.gov.eg/ereceiptapi/04-get-receipt/) define the full
  package structure. [Rate-limit guidance](https://sdk.invoicing.eta.gov.eg/apigovernance/)
  documents 429, 503 and Retry-After. Retrieval retries connection errors and transient
  500/502/503/504 responses with bounded backoff/time budgets and refreshes authentication
  once on 401. No speculative parallel API fetching was introduced.

Intervals are half-open internally. Checkpoints split on millisecond boundaries; API upper
bounds include the entire last millisecond using seven fractional digits, stopping one ETA
timestamp tick before the next boundary. New stored timestamps retain Python/PostgreSQL
microseconds, while raw JSON preserves the original timestamp text. Cairo day bounds are
localized separately to handle DST days of different lengths.

## Initial review validation and performance

- Clean install and targeted `-u ab_tax_eta_archive` upgrade passed in the isolated Odoo 19 DB.
- **27 integration tests passed in 4.187 seconds** (excluding Odoo startup). The suite covers page completion, partial rollback/resume, duplicate detection,
  25 invoice pages without restart, 90-day receipt planning, package split/import/polling,
  cutoff and DST boundaries, same-operation and shared-credential locks, page-size fallback,
  retries, late submissions, independent file regeneration/reuse, and Arabic runtime strings.
- A real `ir.cron.method_direct_trigger()` run with mocked HTTP confirmed that another DB
  transaction can see page one's committed rows/checkpoint after page two fails, followed by
  successful resumption. The script deactivates its test connection when finished.
- An upgrade snapshot comparison passed for document IDs/raw/detail content, a Partial
  checkpoint, error history, a sent file, and a customized seven-minute schedule. This is a
  populated test fixture check, not a production database upgrade rehearsal.
- Odoo-exported POT used to append 40 missing Arabic entries to both catalogs and merge
  needed references without replacing unrelated translations. Babel format checks passed;
  runtime `ar_001` action and new configuration-field labels differed from English.
- Sparse/empty receipt day: prior source performs **24 hourly search probes**; the new mocked
  integration run performs **1 request**, a **95.8% reduction**. A 25-page invoice fixture used
  exactly 25 requests, with no replay at page 20. These are request-count comparisons, not
  measured production throughput or network latency. No production tax-detail speedup is claimed.

## Modified files

- `ab_tax_eta_archive/models/eta_retrieval.py` (new): resumable retrieval, states, scheduling and operation locks.
- `ab_tax_eta_archive/models/eta_policy.py` (new): Cairo cutoff and interval/boundary helpers.
- `ab_tax_eta_archive/models/eta_sync.py`: retained core models, parsing and HTTP helpers; removed obsolete whole-run retrieval paths; shared search locking and retries.
- `ab_tax_eta_archive/models/eta_package.py`: historical package lifecycle, boundaries, download and polling.
- `ab_tax_eta_archive/models/eta_config.py`: configurable safety delay and validation.
- `ab_tax_eta_archive/models/eta_document.py`: submission-window indexes and timestamp precision.
- `ab_tax_eta_archive/models/eta_export.py`: persistent category outcomes, source completeness and retry handling.
- `ab_tax_eta_archive/models/eta_dashboard.py`: yesterday default and partial/error/file reporting.
- `ab_tax_eta_archive/models/__init__.py`: retrieval extension import.
- `ab_tax_eta_archive/views/eta_views.xml`: configuration, progress/file states and icon registration.
- `ab_tax_eta_archive/static/src/js/eta_dashboard.js`, `static/src/xml/eta_dashboard.xml`: Partial counter.
- `ab_tax_eta_archive/static/description/icon.png` (new): application icon.
- `ab_tax_eta_archive/data/cron.xml`: adjustable five-minute defaults.
- `ab_tax_eta_archive/i18n/ar.po`, `i18n/ar_001.po`: Arabic additions and Odoo references.
- `ab_tax_eta_archive/__manifest__.py`: version 19.0.1.1.2.
- `ab_tax_eta_archive/changelog.d`: current changes and corrected recent-commit attribution.
- `qa/ab_tax_eta_archive/`: standalone test/upgrade/cron/translation helpers and this report;
  generated logs, POT, snapshots and filestore are ignored.

## Deployment

1. Take the normal database backup and deploy the addon code. Restart Odoo to load the Python changes.
2. Run only the targeted upgrade, with scheduled workers disabled during it:

   ```sh
   odoo-bin -c <config> -d <database> -u ab_tax_eta_archive --stop-after-init --max-cron-threads=0
   ```

3. Verify each ETA connection's **Safety Delay Hours = 12** (or the agreed delay). Historical
   packages require the taxpayer ERP/invoice credentials even when recent receipts use POS credentials.
4. Set the six existing ETA Scheduled Actions to **5 minutes**, or agreed intervals. Existing
   intervals are intentionally preserved by `noupdate`; upgrading does not forcibly overwrite
   an operator's settings. Fresh installs receive five-minute defaults.
5. Resume scheduled workers. Partial operations resume automatically; failed operations are
   eligible after the retry delay. A manual Retry advances one bounded page/package step.
   Inspect Partial plus its error/checkpoint, not only an ended cron callback/progress card.
6. Let file generation sweep existing dates. Waiting/empty/error entries have no fake downloadable
   file. Existing sent files are retained; changed source data may produce a numbered revision.

No hooks, migrations, deletion, direct business-data SQL, or base-module upgrade are required.

## Reproduce local checks

Use a normal working Odoo Python environment. `odoo_runner.py` is a local Windows fallback
that uses the installed dependencies without modifying the broken virtualenv launcher.

```powershell
"exec(compile(open('qa/ab_tax_eta_archive/test_eta_archive.py', encoding='utf-8').read(), 'qa/ab_tax_eta_archive/test_eta_archive.py', 'exec'))" |
  <python> qa/ab_tax_eta_archive/odoo_runner.py <odoo-source> shell `
  -c <config> -d eta_review_20261125 --no-http --max-cron-threads=0 --data-dir=<isolated-data-dir>
```

Use the same shell loader for `cron_check.py`. For the upgrade snapshot, run `upgrade_check.py`
with `ETA_QA_PHASE=prepare`, perform the targeted upgrade, then run it with `ETA_QA_PHASE=check`.
Those two helpers explicitly refuse other database names; the main suite rolls back fixtures.

## Remaining verification

- **Live ETA was not called.** In preproduction, reconcile a 60–90 day range and a busy day
  exceeding 3,000 receipts against the ETA portal by UUID, including receipts issued and submitted
  on different days. Verify package date filters use the expected submission-date basis: the
  package documentation labels UTC dates but does not explicitly name their basis. Unexpected
  package rows are rejected rather than silently treated as a completed day.
- Confirm both APIs accept the seven-digit inclusive upper bounds and test documents exactly
  around midnight and an adaptive split. Compare IDs on both sides of each boundary.
- Kill a dedicated preproduction retrieval worker after a committed page, restart it, and check
  checkpoint continuation and advisory-lock release. Local checks exercised lock contention,
  exception release and real cron commits, not an OS-level worker kill or multi-host failover.
- Measure live records/minute, HTTP time, DB query time, 429 frequency and file build time before
  tuning intervals or page sizes. Large XLSX construction remains an indivisible per-category
  step; a single very large workbook can exceed the soft slice deadline.
- GNU `msgfmt` is not installed locally. Run `msgfmt --check-format` against both PO files in
  CI/deployment. Babel checks and actual Odoo translation import/runtime verification passed.
- An expired invoice continuation token is retained as an explicit error/checkpoint. If ETA
  invalidates a persisted token, reconcile that one daily window again with a manager-controlled
  checkpoint reset; automatic interpretation of undocumented token-expiry errors is not implemented.
- The 29-day recent-search routing threshold remains conservative and local; ETA can configure
  its actual retention and result/page limits. Confirm those settings with the taxpayer account.
