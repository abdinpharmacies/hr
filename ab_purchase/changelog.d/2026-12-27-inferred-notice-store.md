1f805056 | hager yasser | 2026-12-27 | fix(ab_purchase): preserve selected store on notice first save

- The preceding fix persisted the explicit notice store on first save. This correction removes that selector and restores the earlier effective store routing.

Current changes before commit:

- Remove the notice store selector, its first-save requirement and invoice-to-notice store assignment. Open the batch picker and save general or invoice-linked notices without a notice store value.
- Infer a general notice source store from its latest pending_main movement by ID, including a latest debit. Keep invoice-linked sources in the invoice store. Do not fall back to another store if the inferred store is exhausted or outside the user's company scope.
- Reuse the same inferred movement for candidate availability and notice lines. Preserve the pending/total quantity minimum, paid and bonus caps, stock ownership checks, submission locks and accounting. Native selection and stock stage still depend on the linked invoice store, as before.
- Keep Get All Lines invoice-only as in the original workflow, with positive-availability and duplicate filtering.
- Preserve legacy source-ID/product-code search, positive-stock filtering, supplier rules, approval permissions and archive restrictions. Keep the previously introduced stored notice store_id definition and existing values intact; the field no longer chooses the return store. No additional schema, dependency, hook or security configuration changes.
- Update the Arabic changes summary and mark the earlier explicit-store verification as historical. No new translatable source strings.

Files changed:

- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/notice_batches.py
- ab_purchase/static/lib/notice_batches/picker.js
- ab_purchase/views/ab_purchase_notice_header.xml
- ab_purchase/CHANGES_SUMMARY_AR.md
- ab_purchase/changelog.d/2026-12-27-legacy-batch-search.md
- ab_purchase/changelog.d/2026-12-27-inferred-notice-store.md

Verification:

- Upgraded only ab_purchase successfully on isolated local database codex_opening_clean_20261224, using ports 5069/5072, workers=0 and max-cron-threads=0.
- Passed 50 rollback-only ORM checks: no-store creation, two-store inference, latest negative movement, exhausted latest store without fallback, invoice-store selection, legacy ID/code search and pagination, bonus-only stock, permissions and company scope, archived/submitted and bulk archive guards, general and invoice-linked posting, stock stage/ownership and supplier accounting. Results: /tmp/notice-inferred-store-results.txt.
- Chromium verified the absence of a store selector, numeric legacy batch search/selection, first save without a store payload and correct inferred movement store for both general and invoice-linked notices. Draft saving did not change stock. Results: /tmp/notice-inferred-store-browser-results.txt.
- Python AST, view XML, JavaScript module syntax, both Arabic PO format checks and git diff whitespace validation pass. The Arabic archive view differs from English at runtime.
- Runtime posting checks cover Legacy. Native posting and inter-server receipt were not exercised. Changes remain local to dev-migrate19; no remote or branch19 deployment.
