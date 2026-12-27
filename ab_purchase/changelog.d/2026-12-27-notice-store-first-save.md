fcaaff9f | hager yasser | 2026-12-26 | feat(ab_purchase): add batch search, store-scoped returns and notice archiving

- Added an explicit notice store and locked it after lines are entered.

Files changed in the notice form:

- ab_purchase/views/ab_purchase_notice_header.xml

Current changes before commit:

- Force-save the selected notice store even when the form makes it readonly after adding lines or selecting an invoice.
- Fix the first save of a new general notice: the web client previously omitted the readonly store and the server rejected the otherwise valid draft as missing a store.
- Preserve the existing store, invoice, company, approval and inventory validations. No fields, database structures, dependencies, hooks, security definitions or user-facing strings are added or changed.

Files changed:

- ab_purchase/changelog.d/2026-12-27-notice-store-first-save.md
- ab_purchase/views/ab_purchase_notice_header.xml

Verification:

- Reproduced the error before the fix through Chromium in the isolated local database: the first general-notice save omitted store_id and failed; the invoice-linked save succeeded using the invoice store.
- Upgraded only ab_purchase in codex_opening_clean_20261224 on alternate ports 5069/5072.
- After the fix, both new general and invoice-linked notices send and persist the selected store on their first save, with the original source and expected supplier/invoice links.
- The store remains readonly once lines exist; saving these drafts does not create or change stock movements.
- Server validation and runtime-view checks are recorded in /tmp/notice-first-save-guard-results.txt; browser evidence is recorded in /tmp/notice-first-save-before.txt and /tmp/notice-first-save-after.txt.
- The remote test server was inspected read-only. The fix has not been deployed there.
