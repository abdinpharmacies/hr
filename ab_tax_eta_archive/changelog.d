Current changes before commit:

- Decode ETA invoice source documents returned as either XML or JSON, including UTF-8 byte-order marks and XML namespaces. Preserve the original response and retain UUID, financial amount and tax validation before generating Excel files.
- Let the existing UUID retry queue recover invoices previously blocked by XML source documents. Reject malformed XML and document type declarations.
- Display current retrieval progress and overdue retries on waiting daily files, including saved submissions, safety-delay eligibility and retry times in the viewing user's Odoo timezone. Preserve the required later submission-day coverage before generation.

Files changed: __manifest__.py, models/eta_export.py, views/eta_views.xml, i18n/ar.po, i18n/ar_001.po, changelog.d.

0754ae84 - yahyazakaria22 - 2026-12-19
Fix ETA file generation concurrent transaction conflicts

- Release daily file row locks after each processed category and advance the file scan cursor only after file work commits, allowing concurrent retrieval workers to update connection progress safely.
- Defer concurrent transaction conflicts and overlapping file creation in the ETA retrieval, UUID detail and file-generation cron jobs. Keep previously committed work and retry pending work with a fresh PostgreSQL snapshot.

Files changed: __manifest__.py, models/eta_export.py, models/eta_retrieval.py, models/eta_sync.py, changelog.d.

898b2f94 - yahyazakaria22 - 2026-12-19
Fetch newest ETA dates first using separate ranges and archive timezone

- Configure independent invoice and receipt fetch start dates per taxpayer connection. Initialize both from the existing archive start date during upgrade.
- Prioritize newest eligible submission days for invoice searches, receipt searches and historical receipt packages. Continue runnable newer-day searches ahead of older days while preserving package turns and retry checkpoints.
- Fetch UUID details for the newest eligible issue day first. Request descending receipt results for new pages and preserve the sorting of saved in-progress pagination.
- Respect each stream's date range in detail retrieval, file preparation, Telegram delivery eligibility and dashboard retrieval counts. Retain already archived documents and files.
- Translate both new date fields and their help text into Arabic.
- Initialize the archive timezone from Odoo and use it consistently for submission-day searches, historical packages, issue-date grouping, safety cutoffs and file delivery. Convert the resulting boundaries to ETA's required UTC instants.
- Recheck retrievals from an older timezone without losing package history, saved UUID details or previous file revisions. Correct affected issue-date groupings as the archive resumes.
- Display Odoo-local datetimes in retrieval and dashboard views, show hourly coverage in the archive timezone and write local datetimes into Excel reports.

Files changed: __manifest__.py, models/eta_config.py, models/eta_dashboard.py, models/eta_document.py, models/eta_export.py, models/eta_package.py, models/eta_policy.py, models/eta_retrieval.py, models/eta_sync.py, static/src/js/eta_dashboard.js, static/src/js/eta_window_datetime.js, static/src/xml/eta_dashboard.xml, views/eta_views.xml, i18n/ar.po, i18n/ar_001.po, changelog.d.

a1162651 - yahyazakaria22 - 2026-12-19
Improve ETA authentication with independent invoice and receipt profiles

- Configure independent invoice and receipt taxpayer ERP credentials under one archive connection, retain shared ERP and POS authentication options, and test each profile from the connection form.
- Cache valid access tokens and reserve API request slots in independent credential-scoped transactions. Share limits across connections using the same identity and preserve ETA authentication cooldowns across failed retrieval steps.
- Refresh rejected tokens once, reuse a token already renewed by another worker, validate token lifetimes, prevent repeated failed logins, and send historical receipt package requests through the dedicated receipt ERP profile when configured.
- Restrict authentication state to ETA managers and complete the Arabic and English connection labels and notifications.

Files changed: __manifest__.py, models/__init__.py, models/eta_config.py, models/eta_connection_state.py, models/eta_sync.py, models/eta_export.py, models/eta_package.py, security/ir.model.access.csv, views/eta_views.xml, i18n/ar.po, i18n/ar_001.po, changelog.d.

b5b6a23a - yahyazakaria22 - 2026-12-15
Use UTC days and recover stalled ETA packages, UUID details and Excel files

- Fetch invoices and receipts in 24 UTC hours starting at midnight. Apply the same day boundaries to historical packages, the safety cutoff and delivery scheduling.
- Recheck earlier Cairo coverage before generating UTC files. Correct issue dates from stored timestamps as each stream resumes, keeping UUID details, package history and sent revisions.
- Group Excel rows by UTC issue date and show UTC timestamps. Restore the receipt fetch tables in separate Search and Package tabs.
- Give recent receipt searches a turn during package backlogs. Download available packages after long scheduler delays, use authenticated ready notifications, defer HTTP 204 and renew confirmed expired requests within the existing limit.
- Reject mismatched directions, malformed financial details and invalid package rows. Retry invalid cached details while retaining the archived source. Show the correct unfinished package when a step fails.
- Rebuild changed workbooks even when their row count matches. Keep incomplete files out of delivery, close superseded revisions and require a Telegram message ID before recording delivery.
- Respect reader visibility in detail counts, count failed retrievals once and keep dashboard links tied to the displayed period and connection. Complete both Arabic catalogs.

Files changed: __manifest__.py, controllers/callback.py, models/eta_config.py, models/eta_dashboard.py, models/eta_document.py, models/eta_export.py, models/eta_package.py, models/eta_policy.py, models/eta_retrieval.py, models/eta_sync.py, views/eta_views.xml, static/src/js/eta_dashboard.js, static/src/xml/eta_dashboard.xml, i18n/ar.po, i18n/ar_001.po, changelog.d.

a51f7b67 - yahyazakaria22 - 2026-12-15
Resume incomplete ETA searches and UUID details and show retrieval progress in UTC

- Resume pending invoice and receipt work across short scheduler runs and finish active searches before reopening completed days in the same stream.
- Narrow unstable receipt replays and restart only the affected invoice interval when ETA repeats a continuation token. Keep archived UUIDs and require full retrieval and details before generation.
- Show the blocking submission date and saved count on waiting files. Separate hourly progress, receipt segments and packages into tabs with UTC times, keeping Cairo reporting days.

Files changed: __manifest__.py, models/eta_retrieval.py, models/eta_export.py, views/eta_views.xml, static/src/js/eta_window_datetime.js, static/src/xml/eta_dashboard.xml, static/src/scss/eta_dashboard.scss, i18n/ar.po, i18n/ar_001.po, changelog.d.

8c65c280 - yahyazakaria22 - 2026-12-12
Let later ETA receipt hours progress while unstable intervals retry

- Give later receipt hours a turn when a shorter interval returns inconsistent pages. Keep the day partial until every gap is checked.
- Fetch up to three consecutive receipt pages before rotating to other waiting days.

Files changed: __manifest__.py, models/eta_retrieval.py, changelog.d.

4a2e6d13 - yahyazakaria22 - 2026-12-12
Restore yesterday's ETA retrieval, bound refreshes and show hourly progress

- Show Cairo hourly submission counts and progress on retrievals.
- Let yesterday's retrieval resume up to the safety cutoff so Excel can use the completed day without waiting for today.
- Start at most one completed-day refresh per scheduler batch and avoid recounting the full day after every page.

Files changed: __manifest__.py, models/eta_dashboard.py, models/eta_policy.py, models/eta_retrieval.py, models/eta_sync.py, static/src/js/eta_window_datetime.js, static/src/xml/eta_dashboard.xml, views/eta_views.xml, changelog.d.

2c4b0e9c - yahyazakaria22 - 2026-12-07
Fix receipt retry contention and resume overdue search gaps

- Retry an earlier deferred receipt window when its cooldown expires, even when later hours are still queued.
- Recover a narrow segment with changing hourly totals by searching its enclosing minutes and validating the original timestamp bounds.
- Allow archive rows to reference a connection while workers update its token cache or scheduling fields. Retry wakes the receipt scheduler when a full-day rescan is already queued.

Files changed: __manifest__.py, models/eta_retrieval.py, models/eta_config.py, models/eta_export.py, changelog.d.

766b7a6f - yahyazakaria22 - 2026-12-07
Fix hourly ETA search scheduling and invoice archive accuracy

- Preserve five decimal places for archived amounts, report invoice totals in EGP, and recover invoice searches when ETA repeats a UUID across pages.
- Schedule consecutive Cairo-hour slots for invoices, receipts and historical receipt packages. Rebuild older incomplete non-hourly schedules on their next eligible turn.
- Split invoice slots when ETA rejects the result size or when 1,000 rows still leave another page. Keep archived UUIDs across retries.

Files changed: __manifest__.py, models/eta_policy.py, models/eta_retrieval.py, models/eta_package.py, models/eta_document.py, models/eta_dashboard.py, models/eta_export.py, changelog.d.

e022b50a - yahyazakaria22 - 2026-12-06
fix: recover incomplete receipt days and isolate search rounds

- Recheck pre-upgrade partial receipt days in hourly submission windows, preserving existing UUIDs and adding missed receipts.
- Show only segments from the current search round on the retrieval form and retain previous rounds separately.

Files changed: __manifest__.py, models/eta_sync.py, models/eta_retrieval.py, changelog.d.

9a384955 - yahyazakaria22 - 2026-12-06
fix: display ETA retrieval windows in Cairo time

- Show receipt and package window timestamps in Cairo time with seconds and the UTC offset. Use the same submission-day boundaries for search and historical packages.

Files changed: __manifest__.py, models/eta_package.py, views/eta_views.xml, static/src/js/eta_window_datetime.js, static/src/xml/eta_dashboard.xml, changelog.d.

ba15bc0e - yahyazakaria22 - 2026-12-06
fix: continue full-day receipt retrieval and backfill missed receipts

- Continue other receipt windows while an unstable window waits for retry. Finish only after every window through the next Cairo midnight is covered.
- Recheck the full recent search period daily and request fresh packages on scheduled historical rechecks, retaining earlier package rounds.

Files changed: __manifest__.py, models/eta_retrieval.py, models/eta_package.py, models/eta_sync.py, changelog.d.

205fdc1c - yahyazakaria22 - 2026-12-06
fix: recover narrow ETA receipt searches using the enclosing hour

- Recover a narrow receipt search that returns a timestamp outside its boundary seconds. Verify the enclosing query and save only receipts within the original window.

Files changed: __manifest__.py, models/eta_retrieval.py, changelog.d.

9eea2bb4 - yahyazakaria22 - 2026-12-06
fix: report ETA retry progress and count archived receipts

- Recount saved submission-day UUIDs during manual actions and package imports. Show the checkpoint on retry and advance up to three receipt pages per click.

Files changed: __manifest__.py, models/eta_retrieval.py, models/eta_package.py, changelog.d.

98c95385 - yahyazakaria22 - 2026-12-06
fix: prioritize manual ETA receipt replays before backlog setup

- Give an eligible Fetch Day Again request a turn before historical queue setup and ordinary receipt work.

Files changed: __manifest__.py, models/eta_retrieval.py, changelog.d.

7494a41d - yahyazakaria22 - 2026-12-06
fix: preserve archived receipts during replay and recover unstable searches

- Make Fetch Day Again add missing receipt UUIDs while preserving stored summaries and details for existing receipts across retries.
- Split unstable receipt searches at whole seconds when possible. Restart stale final-millisecond pagination after a five-minute delay.

Files changed: __manifest__.py, models/eta_retrieval.py, models/eta_package.py, changelog.d.

0eb03531 - yahyazakaria22 - 2026-12-06
fix: recover fractional ETA receipt search boundaries

- Recover fractional receipt search boundaries by replaying the affected window and archiving only receipts within its original bounds.

Files changed: __manifest__.py, models/eta_retrieval.py, changelog.d.

aa7ada6f - yahyazakaria22 - 2026-12-06
fix: speed up ETA receipt retrieval and wake waiting exports

- Continue paginated receipt searches within the worker's time budget and wake waiting daily files when submission coverage advances.
- Exclude receipts and invoices inside the safety delay before selecting a detail batch. Reduce redundant reads and scheduler lookups.

Files changed: __manifest__.py, models/eta_retrieval.py, models/eta_export.py, changelog.d.

165a259e - yahyazakaria22 - 2026-12-02
feat: queue a full search for a recent receipt day

- Managers can queue a full search for one recent receipt submission day, preserving archived UUIDs and the previous checkpoint during replay. Repeated clicks keep the active replay position.

Files changed: __manifest__.py, models/eta_retrieval.py, views/eta_views.xml, i18n/ar.po, i18n/ar_001.po, changelog.d.

ec9d1a89 - yahyazakaria22 - 2026-12-02
fix: recover incomplete ETA receipt pagination

- Use ETA's documented `metadata.totalPages` alongside `totalCount` to detect short final pages and avoid requesting pages past the declared end. Repartition inconsistent date ranges without losing saved records.
- Recover legacy page=31/saved=2929 cursors that have no pagination metadata using their stored count/page size, or a bounded near-cap HTTP 400 fallback. Preserve the sanitized ETA diagnostic/correlation ID in `last_error`; leave unrelated 400 failures visible.
- Add regression coverage for both page-31 recovery paths, full child-window completion, short final pages and first-page 400 visibility. Bump module version to 19.0.1.1.6; export the POT and update both Arabic catalogs.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/models/eta_retrieval.py
- qa/ab_tax_eta_archive/REVIEW.md
- qa/ab_tax_eta_archive/test_eta_archive.py
- qa/ab_tax_eta_archive/update_translations.py

Validation (2026-12-02 receipt page 31):

- Exported the module POT from Odoo 19 and merged three translated entries into each Arabic catalog; Babel format checks passed.
- Targeted Odoo 19 module upgrade passed on the isolated database. 78 integration tests passed with web_progress installed; 77 passed and one Arabic runtime test skipped on the clean isolated database without web_progress. Coverage includes both page-31 recovery paths, saved-row preservation, declared short final pages and first-page 400 visibility. `git diff --check` passed. No live ETA/Telegram calls were made.

76f0b31a - yahyazakaria22 - 2026-12-02
fix: recover ETA receipt pages after changing search results

- Recover receipt searches whose total count changes between pages, repeats UUIDs, or loses a later page. Split only the inconsistent window into contiguous child ranges and replay them idempotently instead of retrying the obsolete page forever.
- Retain saved documents, completed coverage and unrelated queued windows; keep parent pagination metadata in the pending checkpoint and concise logs. Do not call an inconsistent or partially replayed window complete.
- Keep the exact checkpoint and a translated recoverable error when the smallest millisecond range remains inconsistent. Existing last-15-day sent-receipt page-two failures recover through the ordinary queue without a global reset or date change.
- Bump version to 19.0.1.1.5 and append the minimum-window error to both Arabic catalogs using the exported POT.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/models/eta_retrieval.py

Validation (2026-12-02 receipt pagination recovery):

- 74 tests passed with the optional progress addon installed; 73 passed and the unavailable Arabic runtime check skipped without it. Fifteen sent-receipt dates each recovered from page=2/saved=100 to 201 unique rows without deleting saved documents.
- Count-change, duplicate-page, disappearing-page, contiguous-window/coverage preservation and minimum-interval regressions passed. Targeted upgrade, preserved fixtures and Python/XML/Babel checks passed; ETA and Telegram remained mocked.

36534487 - yahyazakaria22 - 2026-12-02
fix: avoid ETA detail-state JSON backfill during upgrade

- Fix production upgrade MemoryError caused by the new stored detail-state backfill. Keep invoice/receipt detail states nonstored; compute badges from matching IDs without loading archived JSON.
- Count ready details for Readers using a database aggregate scoped by the caller's ACLs and record rules. Retain raw-data field restrictions without any new stored column or backfill.
- Depend on write_date for badge invalidation, avoiding ORM prefetch of large detail_json dependencies while reflecting same-second updates.
- Bump version to 19.0.1.1.4; add large-payload read guards, record-rule/cache regressions and a real upgrade guard against state backfills. No new UI strings, translations, migrations, hooks, archive changes or checkpoint resets.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/models/eta_dashboard.py
- ab_tax_eta_archive/models/eta_document.py

Validation (2026-12-02 hotfix):

- 69 tests passed with the optional progress addon installed; 68 passed and the unavailable Arabic runtime check skipped without it. Payload guards verify that badge/dashboard reads do not fetch archived JSON; Reader aggregates preserve record rules and same-second state changes remain visible.
- A real targeted upgrade passed with detail-state computes forbidden; archive/checkpoint/sent-file/schedule fixtures and Python/XML/PO checks passed. Production was not accessed; existing archive data requires no repair or reset.

99dbba94 - yahyazakaria22 - 2026-12-02
fix: recover incomplete ETA daily deliveries and remove optional progress integration

- Rotate retrieval globally by last attempt, processing one page per task per turn; rotate detail rows by last attempt and reserve generation time for historical scanning across connections.
- Require submission-day coverage through the four-day holding period and any known later submission day before a category is complete. Keep empty categories explicit and show the first blocked day/retry.
- Invalidate changed summaries' normalized details and queue both old/new issue dates. Force content checks for queued changes even when count/write_date are unchanged; queue stale delivery sources and select only latest revisions.
- Remove both optional progress iterators and unused detail-progress message/argument plumbing. Keep native cron commits, counters and bounded iteration.
- Preserve original detail responses, validate returned UUIDs and finite financial amounts, deduplicate package UUIDs, bound streaming by the slice deadline, and disable automatic within-request retries for package POSTs.
- Persist Telegram retry times including long cooldowns; include Partial retrieval failures and latest file revisions in dashboard counters. Enforce write access before manual retrieval.
- Make the existing UUID-detail state stored and use it for dashboard readiness counts, fixing Reader access without exposing manager-only raw JSON.
- Add required Python dependencies, English/Arabic pairs and version 19.0.1.1.3. No archive deletion, checkpoint reset, start-date change, hooks or global dependency changes.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/models/eta_dashboard.py
- ab_tax_eta_archive/models/eta_document.py
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/models/eta_package.py
- ab_tax_eta_archive/models/eta_retrieval.py
- ab_tax_eta_archive/models/eta_sync.py
- ab_tax_eta_archive/views/eta_views.xml

Validation (2026-12-02):

- 66 regression tests passed with the optional progress addon installed; 65 passed and the unavailable Arabic-runtime check skipped in a clean isolated installation without it. Arabic runtime passed in the upgraded database.
- Clean installation, targeted upgrade, preserved archive/schedule fixtures, real cron commit/restart checks, XML/Python parsing and Babel translation checks passed. Live services, production data, distributed load and GNU msgfmt were not exercised.

8ba029d2 - yahyazakaria22 - 2026-11-25
fix: unblock receipt detail queues and expose fetch progress

- Prevent newer invoice detail work from blocking receipts. Use independent invoice/receipt queue locks, rotate issue dates and connections, and retain a single receipt worker across manual and scheduled runs.
- Add Fetch Missing Details for a specific file/date/stream with a bounded request slice, provider cooldown protection and safe file generation when all details become ready.
- Wake the configured scheduled jobs from manual work too. Schedule deferred requests at the provider cooldown and prevent a currently consumed cron trigger from suppressing its own future retry.
- Remove ETA detail-slice web_progress emissions that left inactive cards looking like concurrent receipt work; report real archive/detail counters, errors, last-batch timing/rate and scheduler enabled/last/next times on daily files instead.
- Rename Record Count to Exported Rows; show Archived Documents, Details Ready, Details Pending and Detail Errors so a zero file count is not confused with missing archive data.
- Append English/Arabic pairs in both catalogs and bump the module to 19.0.1.1.2. Retain records, files and configured scheduled intervals.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/models/eta_config.py
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/views/eta_views.xml

Validation (2026-11-25):

- Passed 48 integration tests, including receipt/invoice independence, date rotation, exclusive receipt workers, source counts, targeted detail fetching and file creation, scheduler visibility, manual wakeups and Retry-After scheduling.
- A real Odoo receipt-detail cron with mocked HTTP processed the older receipt while newer invoices remained pending, generated its workbook, avoided repeated fetches and scheduled a 120-second provider retry.
- Tests run only in eta_review_20261125. No production ETA traffic or production data edits were performed. Server cron-worker settings and live ETA permissions/errors still require verification on the deployment.

26ab0dbe - yahyazakaria22 - 2026-11-25
fix: validate ETA package downloads and rebuild empty export files


- Fix the HTTP wrapper ignoring raw_response: keep package ZIP and 204 responses out of JSON parsing, request binary content, and preserve safe nested/flat error codes, targets and correlation IDs.
- Poll documented, paginated package statuses before downloads. Distinguish preparing/available/failed/expired/missing states, recheck status after 400/404, and renew only confirmed expired requests with retained ID history and a two-renewal bound.
- Replace the generic package-or-new diagnostic with package ID, window and imported offset. Retain package IDs and archive rows when a request is missing or fails.
- Prioritize file dates when details/retrieval finish and pick up existing waiting or unverified files independently of the older sweep cursor. Add targeted Generate Files, scheduled retry cooldowns and independent category outcomes.
- Validate actual XLSX data rows and file-content digests before cache reuse or delivery. Rebuild header-only/invalid files from archived rows, verify newly generated files, expose File Rows and preserve valid sent files without duplicate revisions.
- Add paired Arabic labels in both catalogs, update standalone regression tests and bump to 19.0.1.1.1.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/models/eta_package.py
- ab_tax_eta_archive/models/eta_retrieval.py
- ab_tax_eta_archive/models/eta_sync.py
- ab_tax_eta_archive/views/eta_views.xml

Validation (2026-11-25):

- Passed 38 integration tests in 4.951 seconds. Regression tests cover the actual HTTP wrapper with ZIP/204 responses, safe 400 diagnostics, status pagination, expired/missing/failed packages, bounded renewal, old scan cursors, real XLSX data/UUID/VAT cells, header-only repair and valid sent-file reuse.
- Targeted Odoo 19 upgrade passed in eta_review_20261125. All HTTP is mocked; the live cause of package 205882's HTTP 400 cannot be determined from the correlation ID alone.
- Arabic entries were merged from a fresh Odoo POT and passed Babel checks. Runtime translation checks cover the new File Rows label. GNU msgfmt remains unavailable locally.

9101eed48d32a3427c5671d40a35e7d6219b61c0 - yahyazakaria22 - 2026-11-25
fix: make ETA retrieval resumable and daily exports reliable


- Persist page/window checkpoints, distinguish Partial/Error from completed days, retain diagnostics and remove forced completion progress.
- Enforce Cairo midnight and a configurable safety delay (default 12 hours), including fractional-second boundaries and complete-day export readiness.
- Align receipt retrieval with submission dates while preserving issue-date exports. Enable historical packages with contiguous adaptive windows, bounded polling and resumable imports. Preserve old checkpoint evidence and archived data.
- Remove receipt hourly probes and invoice page-20 restarts; add submission-window indexes, connection reuse and bounded HTTP retries/token refresh.
- Add retrieval queue/operation and shared-credential search advisory locks, retain detail/file/delivery locks, and use adjustable five-minute scheduling defaults.
- Persist independent waiting/details/empty/error/generated file outcomes, retry missing categories, and retain sent revisions. Add the icon, Arabic translations/references in both catalogs and version 19.0.1.1.0.

Files changed:

- ab_tax_eta_archive/__manifest__.py
- ab_tax_eta_archive/changelog.d
- ab_tax_eta_archive/data/cron.xml
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/models/__init__.py
- ab_tax_eta_archive/models/eta_config.py
- ab_tax_eta_archive/models/eta_dashboard.py
- ab_tax_eta_archive/models/eta_document.py
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/models/eta_package.py
- ab_tax_eta_archive/models/eta_policy.py
- ab_tax_eta_archive/models/eta_retrieval.py
- ab_tax_eta_archive/models/eta_sync.py
- ab_tax_eta_archive/static/description/icon.png
- ab_tax_eta_archive/static/src/js/eta_dashboard.js
- ab_tax_eta_archive/static/src/xml/eta_dashboard.xml
- ab_tax_eta_archive/views/eta_views.xml

Validation (2026-11-25):

- Clean installation and targeted upgrade passed in isolated Odoo 19 database eta_review_20261125 with scheduled workers disabled. Upgrade snapshots preserved documents, raw/detail content, checkpoints, errors, a sent file and a custom interval.
- Passed 27 standalone integration tests outside the production addon, covering completion, overlaps, partial failures, long ranges, cutoff/DST boundaries, packages, late submissions, retries, file regeneration and runtime Arabic.
- A real Odoo cron callback with mocked HTTP committed page one, retained it after page-two failure and resumed successfully. Sparse receipt-day requests decreased from 24 hourly probes in the prior source to one measured request.
- No live ETA or Telegram requests were made. Preproduction must verify account limits, package date basis/precision acceptance, worker termination and production throughput. GNU msgfmt is unavailable; Babel and actual Odoo translation runtime checks passed.

f0e12dacfc7ef828363c325527a6efe574c86c3a - yahyazakaria22 - 2026-11-16
fix: decouple ETA file generation and improve retrieval performance


- Separate local Excel generation from Telegram uploads with an independent, resumable generation job. Generate every ready archive date regardless of the Telegram delivery start date or four-day send wait.
- Keep delivery date limits on sending only; validate that saved files still match their complete source rows before sending, retain explicit manual requests and preserve sent revisions when source data changes.
- Track source update timestamps and row counts to reuse unchanged files without rebuilding them; reuse Excel style objects rather than allocating fonts and alignments for every cell.
- Fetch only fields needed for UUID detail updates, wake detail jobs when search imports progress and wake generation after details become ready. Target 0.55-second raw-request spacing while retaining Retry-After cooldowns, day/type order and duplicate-run guards.
- Give details, local generation and delivery independent task locks. Isolate malformed file data so one failing date/category does not stop other ready files.
- Add English/Arabic labels for the generation/delivery jobs, generation scan date and source timestamp in both Arabic catalogs.

Files changed:

- ab_tax_eta_archive/models/eta_config.py
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/models/eta_sync.py
- ab_tax_eta_archive/data/cron.xml
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/changelog.d

Validation (2026-11-15):

- Targeted ETA upgrade passed in isolated eta_validation_20261115 with alternate ports and cron disabled. Exported the Odoo 19 POT, validated both PO catalogs with Babel and verified the new generation action in ar_001. GNU msgfmt remains unavailable locally.
- Passed 11 end-to-end groups using actual XLSX files and mocked HTTP: independent task locks, generation outside delivery limits, pending-detail holds, malformed-data isolation, unchanged-file reuse, delivery bounds/deduplication, stale-file safety, numbered corrections, day/type detail order, cached tokens, throttle deferral, translations and reader ACLs.
- Local 500-row Excel benchmark: prior implementation 3.032 seconds; optimized implementation 1.828 seconds (1.66x throughput, about 40% less time). Production performance remains unmeasured.
- Minimum observed invoice-request interval was 0.547 seconds; every tested one-second window had at most two starts. Verified a 120-second Retry-After suppressed further requests and left the UUID pending.
- All fixtures were rolled back; no live ETA or Telegram requests were made. Temporary tests and generated artifacts are excluded from the addon.

4e529760709c5310254e767728a889639ae74f27 - yahyazakaria22 - 2026-11-15
fix: close stale ETA detail progress entries

- Close the current detail callback's web progress entry when a partial batch ends, is deferred or raises an exception. Unfinished UUIDs remain queued for later callbacks, preventing stale progress cards from suggesting duplicate running jobs.
- Reuse the existing operation description and leave shared web_progress components, API pacing, retrieval ordering and overlap protection unchanged.

Files changed:

- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/changelog.d

Validation (2026-11-15):

- Targeted ETA module upgrade passed in eta_validation_20261115 with alternate ports and cron disabled.
- Tested real web.progress persistence for partial, deferred and failed batches. Each callback ended with a done progress entry and disappeared from active operations; all unfinished UUIDs stayed pending and the task lock released.
- Rolled back archive fixtures and removed only the test's transient progress rows. No external HTTP calls were made. No user-facing strings changed.

522e0b92d2657443712254e0fa0cb5cd1004d244 - yahyazakaria22 - 2026-11-15
feat: order ETA detail retrieval and prevent overlapping runs

- Retrieve eligible UUID details newest day first, with invoices before receipts for each day; only then continue to the previous day. Preserve issue-time order across interleaved directions and connections.
- Keep invoice and receipt scheduled jobs separate, coordinate their queue head, prioritize the invoice cron and trigger the next task after releasing the queue lock. Avoid duplicate pending trigger records.
- Guard the detail queue with a PostgreSQL transaction advisory lock on a dedicated cursor so scheduled/manual duplicate runs cannot overlap, even across progress commits. This bounded lock query does not modify business data and releases on failure or worker exit.
- Align pending-detail indexes with date/issue-time ordering while retaining bounded batches, pooled HTTP sessions, cached tokens, 0.6-second request pacing and persisted Retry-After cooldowns.
- Identify the operation in web progress descriptions with invoice/receipt type, sent/received direction and issue date. Maintain all four descriptions in both Arabic catalogs.

Files changed:

- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/models/eta_document.py
- ab_tax_eta_archive/models/eta_sync.py
- ab_tax_eta_archive/data/cron.xml
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/changelog.d

Validation (2026-11-15):

- Targeted ETA module upgrade passed in eta_validation_20261115 with alternate ports and scheduled jobs disabled.
- Passed seven validation groups using actual PostgreSQL locks and mocked ETA HTTP: day/type order, interleaved issue-time order, inactive/future/retry-cooling exclusions, token reuse, request pacing, 429 deferral, deduplicated task handoff and priorities.
- Verified a second worker cannot acquire the detail lock after the main worker commits, duplicate entry points do not execute their batches, and locks release after deliberate exceptions. Verified handoff happens after releasing the lock.
- Minimum observed invoice-request interval was 0.593 seconds, with at most two starts in every tested one-second window. A 120-second Retry-After response persisted a longer cooldown and left the UUID pending without another HTTP call.
- All fixtures were rolled back; no live ETA or Telegram requests were made. Temporary tests are excluded from the addon.
- Progress descriptions: targeted module upgrade passed, exported the Odoo 19 POT, checked both PO catalogs with Babel, and verified all four English/Arabic runtime messages include the correct operation, direction and date. GNU msgfmt remains unavailable locally.

c8ccaadd9d324034dbad211878204ba892445550 - yahyazakaria22 - 2026-11-15
fix: recover missing ETA Telegram delivery days

- Generate and send each daily file when its own invoice/receipt direction has finished retrieval and UUID details are ready; unrelated failed streams no longer block the whole date.
- Save the next automatic Telegram scan date so older missing days are reached across cron time limits. Wrap at the configured start date and retry blocked dates on later sweeps.
- Preserve queued delivery requests after failed sends and clear them only after successful delivery.
- Log the specific date/category waiting for retrieval or UUID details, and translate the checkpoint label and revised manual-send validation in both Arabic catalogs.

Files changed:

- ab_tax_eta_archive/models/eta_config.py
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/changelog.d

Validation (2026-11-15):

- Targeted ETA module upgrade passed in eta_validation_20261115 with alternate ports and cron disabled.
- Generated actual XLSX files with all Telegram HTTP calls mocked. Verified independent stream delivery, recovery of the 2026-11-04 example, missing-detail hold/recovery, no duplicate sends, retained failed requests, manual-send validation and resume after a forced time-budget interruption.
- Verified both Arabic catalogs with Babel and Arabic runtime field translation, plus denied reader writes to the delivery checkpoint. All fixtures were rolled back.
- The local abdin_replica19 database has no ETA archive tables, so the actual production delivery status for 2026-11-04 could not be inspected. No live ETA or Telegram requests were made.

6ab70466d834be981daec025b790784c08db457e - yahyazakaria22 - 2026-11-15
feat: optimize ETA retrieval and configure Telegram delivery start

- Restore invoice UUID detail retrieval and separate invoice/receipt discovery and detail fetching into four scheduled jobs. Preserve the existing invoice job XML IDs on upgrade.
- Select bounded 80-row detail batches, prioritize never-attempted rows, and index only pending detail rows instead of repeatedly scanning the completed archive.
- Reuse pooled HTTP connections and cache OAuth tokens until their advertised expiry, with a 60-second renewal margin and one refresh on a detail-request HTTP 401.
- Reserve independent invoice/receipt raw-request slots targeting 0.6 seconds apart across cron workers and duplicate connections using the same ERP/POS identity.
- Persist HTTP 429/503 cooldowns beyond Retry-After, including exhausted search retries; support numeric and HTTP-date headers and leave throttled or time-budget-deferred work queued.
- Reduce invoice search pacing from 2.1 to 0.6 seconds per call, preserve pagination validation and receipt date/result limits, and avoid rewriting unchanged search rows.
- Maintain English source labels and both Arabic catalogs for the split scheduled jobs and protected authentication/rate state fields.
- Expose Telegram Delivery Start Date in connection settings and apply it inclusively to automatic unsent-file delivery. Fall back to the archive start date when empty, retain the four-day automatic wait and preserve explicit manual delivery requests.

Files changed:

- ab_tax_eta_archive/models/eta_config.py
- ab_tax_eta_archive/models/eta_document.py
- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/models/eta_sync.py
- ab_tax_eta_archive/data/cron.xml
- ab_tax_eta_archive/views/eta_views.xml
- ab_tax_eta_archive/i18n/ar.po
- ab_tax_eta_archive/i18n/ar_001.po
- ab_tax_eta_archive/changelog.d

Validation (2026-11-15):

- Installed and targeted-upgraded ab_tax_eta_archive in the isolated eta_validation_20261115 database with workers and scheduled jobs disabled and alternate ports 5069/5072.
- Passed 12 mocked behavioral/access check groups: stream isolation/idempotency, OAuth reuse, duplicate-identity pacing, per-endpoint reservations, cooldowns, Retry-After formats, final search throttles, 401 renewal, raw payload parsing, both detail cron flows, cron XML records, and denied reader access to credentials/caches.
- Passed Python/XML syntax and both PO catalog/message-format checks (266 messages each); exported the Odoo 19 POT and verified a scheduled action differs between en_US and ar_001 at runtime.
- GNU msgfmt was unavailable locally; Babel validated PO syntax and message formats instead.
- Follow-up checks passed for inclusive Telegram delivery dates, future dates, the empty-date fallback, sent-file deduplication and the existing four-day wait. Verified the new field is visible and translated in ar_001; both updated catalogs pass Babel checks.
- Measured 10 rate reservations across independent PostgreSQL transactions: minimum 0.594 seconds, mean 0.600667 seconds, maximum 0.609 seconds; every tested one-second window contained at most two starts. The first receipt reservation used its independent budget without waiting. ETA publishes a two-request/second cap for these APIs, implying 0.5-second spacing for evenly paced calls; this local timing test does not establish a live server acceptance threshold.
- No live ETA or Telegram requests were made. Production throughput remains unmeasured. Validation scripts and generated assets are excluded from the addon package.

SDK references:

- https://sdk.invoicing.eta.gov.eg/apigovernance/
- https://sdk.invoicing.eta.gov.eg/integrationpractices/
- https://sdk.invoicing.eta.gov.eg/api/01-login-as-taxpayer-system/
- https://sdk.invoicing.eta.gov.eg/einvoicingapi/08-get-document/
- https://sdk.invoicing.eta.gov.eg/ereceiptapi/04-get-receipt/

Recent relevant commits:

ec21df7dfae641390db809b989b940bb352ee7e0 - yahyazakaria22 - 2026-11-04
fix: pace ETA receipt raw requests using SDK rate limit

- Pace receipt raw requests at 0.6 seconds between starts.
- Keep the pacing checkpoint precise across cron callbacks.

Files changed:

- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/changelog.d

3ba879d79af61720c93cfe2c9ad65282beb5df97 - yahyazakaria22 - 2026-11-04
fix: fetch receipt UUID details only in 10000-row batches

- Pause invoice details while draining the receipt backlog.
- Select up to 10,000 eligible receipt UUIDs per batch.

Files changed:

- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/changelog.d

ecc63290b0368967294e6943c98ec89c1f8b2cac - yahyazakaria22 - 2026-11-04
fix: fetch ETA invoice details directly from raw

- Fetch invoice details directly from the raw endpoint.
- Remove the extra details request and parsing fallback.

Files changed:

- ab_tax_eta_archive/models/eta_export.py
- ab_tax_eta_archive/changelog.d
