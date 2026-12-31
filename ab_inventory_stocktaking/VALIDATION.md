Commit: d3b44776ce7df4a4ac6acf8cd70a3787580e8c51
Author: Mohamed Fawzy
Date: 2026-12-28
Subject: ab_inventory_stocktaking/DOCS: document branch workflows and validation evidence
- Document Branch counting, remote ownership, recovery and validation evidence.
Files changed:
- README.md
- VALIDATION.md
- changelog.d

Commit: 35f734752b824761c73c4fc85593d6df63a08b2b
Author: Mohamed Fawzy
Date: 2026-12-26
Subject: ab_inventory_stocktaking/ADD: add branch counting workspace and queued stock adjustments
- Add Branch counting sessions, stock adjustments, queued Central delivery,
  workflow access controls and English/Arabic screens.
Files changed:
- README.md
- VALIDATION.md
- __init__.py
- __manifest__.py
- allocation.py
- changelog.d
- data/queue_job.xml
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/inventory.py
- models/stocktaking.py
- restricted_changes.d
- security/ir.model.access.csv
- security/record_rules.xml
- security/security_groups.xml
- static/description/icon.png
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml
- views/stocktaking.xml

Current changes before commit:
- Match the POS product-card arrangement with Current from the group's Expected,
  compact price/currency, local report and cached aggregate balances. Reuse the
  normal-permission POS cache reader at opening in batches, including catalog
  barcode products; keep refresh/report local and unknown totals explicit.
- Move Counted directly before Expected and rename Prices to Batch Group.
- Match the POS workspace layout and controls inside this module: compact
  document rail with integrated upload, summary counters, product cards,
  inline price/type/stock filters, count table and batch-group pills.
- Highlight/focus a count row on selection and return to search with Enter;
  preserve barcode focus, 0.1 spinner steps and existing local/save workflows.
- Add English/Arabic details and return-to-search labels; verify desktop,
  compact and RTL layouts with the module's own components and styles.
- Display UoM from recorded batch uom_sales_id and convert Price, Expected,
  Counted and differences for presentation while retaining reference-unit
  allocation and requests. Include recorded unit conversion in stock proofs.
- Include permitted catalog barcodes in startup snapshots; Barcode mode adds a
  unique scan directly and focuses Counted without an extra Enter. Preserve
  shared-code choices and existing counts on repeated scans. Keep unverified
  catalog counts in local Draft for review and block database/stock submission.
- Set Counted input arrow increments to 0.1.
- Render the counting window before awaiting startup snapshots, keeping editing
  locked during initialization instead of leaving the Odoo action blank.
- Keep counting sessions, documents, search, barcode lookup, group additions,
  preload, recount, switching and closing in IndexedDB after startup reads.
- Make Save Draft durably prepare a complete local document, remove the
  separate Mark Ready control, and project earlier local prepared counts.
- Add optional cloud upload on each document card; upload a database draft or
  Ready proposal without posting stock. Only explicit upload/store actions write.
- Validate owner/store/company, products, stock tokens, revisions and expected
  projections before native atomic posting; preserve exact shortage recovery.
- Persist immutable browser request identities, durable owner receipts and
  explicit rejection/acknowledgment recovery; prevent cross-tab overwrites.
- Flag held or unverifiable groups for review without blocking other groups;
  support local storage failure retry and retain uncertain deliveries locked.
- Preserve Advanced Search using opening product data, automatic lookup,
  Counted selection and POS Prices badges. Restore the original plain progress
  bar and integrate the cloud upload at the bottom right inside each card.
- Maintain both Arabic catalogs and document native, remote, protocol and real
  IndexedDB browser validation. Keep PostgreSQL fields/security/dependencies
  unchanged in the implementation; the approved dependency upgrade was test-only.
Files changed:
- README.md
- VALIDATION.md
- __manifest__.py
- changelog.d
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/browser_drafts.py
- models/remote_operation.py
- models/stocktaking.py
- remote_protocol.py
- static/src/draft_storage.js
- static/src/draft_workspace.js
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml

### Empty initial product results — 2026-12-30

- Product results and pagination stay empty for an empty/whitespace-only query. No empty-state message is shown before typing. The blank-query guard runs before cached product filtering. Clearing the query removes results without changing counted lines; filters alone do not populate results. Startup snapshots and explicit preload retain their existing behavior.
- The mounted Owl/real IndexedDB harness passed 62 checks, including opening with no cards, whitespace, starting lookup after typing, clearing results while preserving counts and changing filters with an empty query. Existing barcode, local persistence, focus, cache-report and submission recovery checks still pass. ORM transport is mocked.
- JavaScript syntax, XML parsing and whitespace checks passed. No user-facing strings were added or changed, so both Arabic catalogs remain applicable. No database upgrade or user-service restart was performed for this UI-only change. Artifact: /tmp/stocktaking_indexeddb_browser_results.json.

### Documents list-and-details section — 2026-12-30

- Source review: POS Bill Wizard uses Branch ORM search/details requests and
  reports errors without a browser fallback. Central availability and Branch web
  server availability are separate. Stocktaking retains its existing owner route.
- Mounted Owl with real IndexedDB and mocked ORM transport passed 23 checks:
  no-request opening, 20-card pagination, selected details, cached labeling,
  product/state/source filters, empty results, explicit zero counts, failed and
  successful refresh, preserved local drafts, unchanged delivery state,
  wrong-store selection rejection, return to counting, pending-delivery editing
  locks and original-identity preservation without resubmitting stock operations.
- Browser layouts passed at 1600px LTR, 768px LTR and actual 375px RTL with no
  horizontal page overflow. These are isolated component layouts, not the live
  Odoo web client or an Arabic translation-endpoint verification.
- JavaScript/XML syntax, SCSS compilation, both PO format checks and frontend
  translation markers passed. New terms were extracted with Odoo 19's QWeb source
  extractor to /tmp/stocktaking_documents_section_source.pot and merged into both
  Arabic catalogs; no database-backed module POT export or upgrade was performed.
- Artifacts: /tmp/stocktaking_documents_section_browser_results.json,
  /tmp/stocktaking_documents_section_layouts.json and
  /tmp/stocktaking_documents_section_375_rtl.png. Live owner HTTPS, current-user
  Odoo runtime and offline cold-start remain unverified. Temporary Chrome exited.

### Native on-demand loading — 2026-12-30

- Scope: local `/opt/odoo19/worktrees/custom-addons-branch19`, branch `branch19`.
  Implementation changes stay in this addon. No fields, dependencies, hooks,
  security XML/CSV, demo deployment or managed-process restart changed.
- Read-only before/after measurement used database `branch19`, existing actor 2,
  native store 27 (فرع العروبة 1 سوهاج). Fresh ORM process/registry startup was
  excluded. The final measured directory plus `browser_open` took **0.034078s**,
  versus **16.688821s** for the previous directory/full-snapshot preparation.
  Serialized native opening DTOs were **1,666 bytes**; the previous live HTTP
  full-snapshot response was **21,095,319 bytes**. Formats/envelopes differ, so
  these sizes describe the actual workloads rather than identical wire formats.
- Final native catalog sample: 24 candidate products, 11 stock groups,
  **0.077166s**, 17,201 bytes. Document headers: 14 returned (20 maximum per page),
  **0.074341s**, 2,554 bytes, without count lines. These are single measurements
  of server/ORM work, not latency percentiles or a live Firefox opening time.
- Targeted upgrade of `ab_inventory_stocktaking` passed on isolated database
  `codex_stocktaking_branch_20261226`, HTTP/gevent 5069/5072, workers 0 and cron
  threads 0. Final log: `/tmp/stocktaking_lazy_upgrade_final.log`.
- Actual ORM/native workflow harness passed **69 checks** with fixtures rolled
  back: lightweight opening, 24-product bounds, exact-code priority, blank search,
  product-ID refresh, temporary/catalog barcodes, denied private/dotted domains,
  public-actor/cross-store access, scoped stock-proof equivalence, precise
  25→5→25 recovery on original batches, Ready predecessor projection, unchanged
  inventory on upload, replay/lost-ack idempotency, stale stock rejection and
  queue-failure rollback. Existing test DB had no ordinary non-officer internal
  actor fixture; that additional actor case was not executed. Source review
  confirms `_store(posting=True)` precedes each new read API's scoped work.
- Mounted real Owl/IndexedDB harness passed **42 checks** with mocked ORM/network:
  no full scan/background stores on opening; paged search/documents; deferred
  display totals; stale-response guards; loaded-only outage search; explicit-zero
  persistence; incomplete/shared barcode handling; deferred expected quantities;
  same-request locks; cached detail browsing; failed uncached store selection;
  legacy full-cache retention and compatibility before Python reload. It uses
  the actual addon classes/templates, not the user's Firefox profile.
- Browser layouts passed at 1600px LTR, 768px LTR and actual 375px RTL without
  horizontal page overflow. Artifacts: `/tmp/stocktaking_lazy_browser_results.json`,
  `/tmp/stocktaking_lazy_layouts.json`, `/tmp/stocktaking_lazy_375_rtl.png`.
- Odoo 19 module POT export: `/tmp/stocktaking_lazy.pot`. Five new UI terms were
  merged into both Arabic catalogs, preserving existing msgids/translations and
  adding the backend marker for the newly reused counting-document error.
  Both catalogs pass `msgfmt --check-format`. All five terms passed the real
  `/web/webclient/translations` endpoint in both `ar` and `ar_001` on the isolated
  temporary server. It exited and ports 5069/5072 were verified released.
- The managed local server on 4094 still returned no `browser_lazy` capability
  when checked. New assets retain the previous compatible path until PyCharm
  reloads Python; restarting that managed process was left to the user. Remote
  stores retain the existing owner snapshot protocol; lazy owner routing was
  not deployed or tested over live multi-instance HTTPS. Full Preload and native
  submission response snapshots retain their existing broader reads.
- Sources/evidence: `/tmp/stocktaking_lazy_profile_result.json`,
  `/tmp/stocktaking_lazy_native_test.py`, `/tmp/stocktaking_lazy_native_odoo.log`,
  `/tmp/stocktaking_lazy_http_ar.json`, `/tmp/stocktaking_lazy_http_ar_001.json`,
  `/tmp/stocktaking_runtime_capability_result.json`. Temporary test tools remain
  outside the addon; no test fixtures/caches are part of the production source.

### POS-style stocktaking sidebar — 2026-12-30

- Scope: local worktree `/opt/odoo19/worktrees/custom-addons-branch19`, branch
  `branch19`, addon `ab_inventory_stocktaking` only. No backend methods, fields,
  dependencies, hooks, ACLs/groups/rules, shared POS components or demo changed.
- Sidebar now shows ten numbered slots per page for the selected session, using
  the POS two-column cards, watermarks, counters and remove controls. Empty slots
  offer a new document or the existing Documents browser. Uploaded/posted records
  remain immutable here. Ready keeps its stocktaking meaning.
- Actual draft-workspace class passed **32 model checks**: legacy slot assignment,
  explicit/reused/invalid/duplicate slots, untouched count chronology and payload
  contract, local-only removal, uploaded/posted/conflict protection, three pending
  delivery locks, dependent Ready counts, independent groups, atomic ID validation,
  safe bulk chains and slot preservation on server merge.
- Mounted Owl with real IndexedDB and mocked ORM/core-dialog services passed
  **39 browser checks**: exact slot selection/persistence, counter semantics,
  confirmed/cancelled removal, stale-session confirmation rejection, protected
  uploads, no inventory/server-delete call from removal, larger sessions/paging,
  locked controls, cache-write conflicts, collapsed view and create/restore flow.
  Intentional cloud upload used mocked transport. This is isolated browser
  execution, not an operation against the user's Firefox cache or live stock.
- Responsive browser checks passed at 1600px expanded/collapsed, 768px expanded
  and actual 375px RTL expanded/collapsed. Each view kept ten slots, the intended
  one/two-column layout and no horizontal page overflow. Arabic preview used the
  actual `ar_001.po` translations and passed three sidebar-label checks.
- Targeted `-u ab_inventory_stocktaking` passed on isolated local database
  `codex_stocktaking_branch_20261226`, ports 5069/5072, workers/cron threads 0.
  Log: `/tmp/stocktaking_sidebar_upgrade.log`. The module POT was exported from
  Odoo 19 before merging 22 new terms into both Arabic catalogs. Both pass
  `msgfmt --check-format`; all 22 terms passed the real translation endpoint in
  both `ar` and `ar_001`. Temporary HTTP server exited; both ports were verified
  released. No user-managed process was stopped or restarted.
- Security boundary: removal mutates browser draft data only and sends no unlink
  or history-deletion RPC. Existing native backend authorization/immutability is
  unchanged. Store/session identity and the confirmed document set are rechecked
  at execution; IndexedDB version conflicts block further edits.
- Existing lazy-loading browser regression suite passed all 42 checks against
  the completed sidebar, including search, offline recovery, counting, store
  isolation and bounded document loading. Results:
  `/tmp/stocktaking_lazy_browser_results.json`.
- Artifacts: `/tmp/stocktaking_sidebar_model_results.json`,
  `/tmp/stocktaking_sidebar_browser_results.json`,
  `/tmp/stocktaking_sidebar_layout_results.json`,
  `/tmp/stocktaking_sidebar_preview.png`,
  `/tmp/stocktaking_sidebar_ar_browser.png`,
  `/tmp/stocktaking_sidebar_http_ar.json`, `/tmp/stocktaking_sidebar_http_ar_001.json`.
  Runtime addons contain no new test files or fixtures. Live owner HTTPS was not
  exercised by this sidebar-only task; pending delivery was simulated.
## POS-style balance filters — 2026-12-30

- Mounted the actual Owl template, component and IndexedDB workspace with mocked
  ORM responses: 10 checks passed for strip order/count, independent and combined
  cached-total/current-store filters, delayed totals and barcode bypass/disable.
- Browser layout checks passed at 1600px/768px LTR and 375px RTL without page
  overflow. Results: `/tmp/stocktaking_balance_filters_browser_results.json`;
  layouts: `/tmp/stocktaking_balance_filters_layouts.json`.
- Exported the module POT through Odoo 19 and appended the two new tooltip
  translations to both Arabic catalogs. Both passed `msgfmt --check-format`.
- Targeted upgrade on `codex_stocktaking_branch_20261226` completed with exit 0,
  HTTP/gevent 5069/5072, workers/cron disabled and stop-after-init. No running
  user process was stopped. The isolated temporary filestore logged a missing
  pre-existing attachment; module loading completed. Log:
  `/tmp/stocktaking-filter-upgrade.log`.
- Runtime webclient translation reads returned both new tooltips in `ar` and
  `ar_001`; the workspace action differs between `en_US` and `ar_001`.
  The user's live browser session was not exercised.

## Draft-slot confirmation — 2026-12-30

- The module-scoped dialog now uses New Document/Restore Draft tabs, a read-only
  store and a separate Create action. Existing occupied slots retain their normal
  selection behavior. The native stock, authorization and upload paths are unchanged.
- Ten isolated browser checks passed with the actual Owl component/templates and
  IndexedDB, mocked core Dialog/ORM: opening/closing does not create, store display,
  tab switching, exactly one document in the selected slot and original session,
  persistence, no server writes on creation, and restore navigation.
  Results: `/tmp/stocktaking_slot_browser_results.json`.
- Targeted module upgrade passed on `codex_stocktaking_branch_20261226`, ports
  5069/5072, workers/cron disabled, stop-after-init. Log:
  `/tmp/stocktaking-slot-upgrade.log`. No user-managed process was restarted.
- Exported `/tmp/stocktaking-slot.pot` through Odoo 19; appended three translated
  terms to both Arabic catalogs. Both pass `msgfmt --check-format`. Five dialog
  terms match their Arabic catalogs through the real webclient translation
  endpoint in both `ar` and `ar_001`. Temporary HTTP server stopped and both
  ports were verified released.
- This verifies local UI behavior with mocked transport, not the user's active
  browser or live cross-Branch HTTPS. No security configuration or schema changed.

## Scoped upload and posting — 2026-12-31

- Limit pre-submit verification and document-line catalog construction to the
  explicit submitted product IDs and price/expiry group keys. Return a partial
  acknowledgment with only the submitted documents and refreshed groups. Keep
  native source-batch, shortage/recovery, projected quantity, session revision,
  actor, store, company and request-identity checks in place.
- 32 focused ORM assertions passed on `codex_stocktaking_branch_20261226`, with
  rolled-back fixtures and mocked Central transport. Tests forbid full snapshots,
  global barcode loading and display-total queries during upload/post. They cover
  blank and prepared uploads, empty documents, updates, exact 25→5→25 movements,
  Save All, cross-document recovery, replay, stale stock/quantity, wrong owner,
  company/product, public/foreign-store denial and queue-failure rollback.
  No ordinary non-officer internal user existed in this isolated database; its
  direct native-submit variant was not executed. Remote tests below cover an
  explicit ordinary internal fixture.
- The first single-line upload in that isolated fixture took 0.1279 seconds,
  executed 96 queries and returned 3,478 JSON bytes. Empty upload took 0.0211
  seconds/36 queries; the two-document post took 0.1788 seconds/193 queries.
  These local fixture timings are not before/after measurements of a deployed
  Branch. Results: `/tmp/stocktaking_scoped_native_results.json`; harness:
  `/tmp/stocktaking_scoped_native_test.py`.
- 66 remote ORM/protocol assertions passed with mocked transport, including the
  compact response, exact movements, replay, queue reload, unauthorized actors,
  uncertain delivery, destination changes, durable acknowledgments and both
  Arabic language codes. Results: `/tmp/stocktaking_scoped_remote_results.json`.
- 12 workspace merge checks passed for same-product untouched price groups,
  unrelated products/barcodes/issues, cached balances, slot/session identity,
  dependent stock proofs, removed affected groups and owner mismatch. Eleven
  mounted Owl/real IndexedDB browser checks passed for upload, Save All, compact
  replay after a lost response and persistence without full preload. An additional
  32 existing sidebar/workspace checks passed. Artifacts:
  `/tmp/stocktaking_scoped_merge_results.json`,
  `/tmp/stocktaking_scoped_browser_results.json`.
- Targeted `-u ab_inventory_stocktaking` passed on the isolated Branch database,
  with ports 5069/5072, workers/cron disabled and stop-after-init. Log:
  `/tmp/stocktaking_scoped_upgrade.log`. The test filestore still contains the
  previously observed missing attachment reference; the upgrade completed.
- No UI source text changed. Both unchanged Arabic catalogs pass
  `msgfmt --check-format`. No fields, dependencies, security records, wire action
  allowlists or Central source files changed. Deploy the Branch Python and JS
  together; old stored full receipts remain readable. No remote deployment,
  managed-service restart or live stock operation was performed for this change.

## Large cached-document rendering — 2026-12-31

- User-supplied Firefox console evidence identifies a script timeout inside
  `cardTotalBalance` while Owl renders the counting table. The deployed server
  returned workspace/bootstrap requests in approximately 12–20ms; completed
  historical receipts were acknowledged and no active stocktaking database wait
  was observed. Prior receipts contain about 21MB of full-store data with 12,685
  groups, 11,523 products and 16,207 barcode entries. This distinguishes the
  observed frontend timeout from an unconfirmed IndexedDB lock.
- Replace repeated linear product/variant searches during rendering with
  snapshot-scoped lookup maps. Preserve cache updates and rebuild indexes when
  their source snapshot, arrays or lengths change. Render at most 100 count
  rows per page, keeping progress and business actions over all document lines.
  Barcode/focus and missing-count validation select the appropriate page.
- Eighteen mounted Owl/real IndexedDB assertions passed with synthetic cached
  data of the same group/product/barcode counts and a 12,685-line draft. Restore
  plus initial render took 1,790.5ms in isolated Chrome. Checks cover bounded
  DOM rows, 20,000 indexed lookups, paging, last-row focus, busy-state protection,
  off-page blank-count validation, explicit zero, index refresh, document
  switching and complete durable draft/slot retention without upload/post RPC.
  This is a synthetic Chrome reproduction, not access to the user's Firefox
  storage. Artifact: `/tmp/stocktaking_large_restore_browser_results.json`.
- Reuse the existing English Previous/Next labels and their existing Arabic
  translations in both catalogs. No schema, access configuration, native stock
  workflow or IndexedDB format/data deletion is part of this fix.
- Eleven existing mounted upload/Save-All/lost-response recovery checks passed
  with the final templates. Targeted module upgrade passed on isolated database
  `codex_stocktaking_branch_20261226`, ports 5069/5072, workers/cron disabled,
  stop-after-init; log `/tmp/stocktaking_render_upgrade.log`. Both unchanged
  Arabic catalogs pass `msgfmt --check-format`; Previous/Next retain their
  existing frontend translation references. No browser storage format or data
  was changed, and the exploratory storage-wait edit was excluded after the
  Firefox timeout stack identified rendering as the observed failure.

2026-12-31: POS-style search result keyboard navigation
- Target: local /opt/odoo19/worktrees/custom-addons-branch19, branch19.
- Sixteen mounted Owl/Chrome checks passed using the actual module JavaScript,
  template, styles and real IndexedDB with mocked ORM transport: initially no
  selected result, Down selects/focuses the first card, active styling, next/last
  result boundaries, previous result, Up returns to selected search text, tab
  focus synchronization, Enter adds the focused group, native quantity arrows,
  quantity Enter returns to search, F2 reset, independent refresh/report controls,
  busy guard, empty results and no stock submission during navigation.
  Artifact: /tmp/stocktaking_keyboard_browser_results.json. Harness:
  /tmp/build_stocktaking_keyboard_browser.py and
  /tmp/run_stocktaking_keyboard_browser.py. Chrome focus emulation is enabled;
  these checks do not exercise a live Odoo browser session or stock posting.
- Targeted ab_inventory_stocktaking upgrade passed on isolated database
  codex_stocktaking_branch_20261226, /tmp/stocktaking-filter-validation.conf,
  ports 5069/5072, workers=0, cron=0 and stop-after-init. Log:
  /tmp/stocktaking_keyboard_upgrade.log. No user-managed service was restarted.
- JavaScript module syntax, XML/Owl template compilation, both unchanged Arabic
  catalogs with msgfmt --check-format and git diff --check passed. No user-facing
  strings were added or changed, so no translation entries were required.
