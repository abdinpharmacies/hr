fcaaff9f | hager yasser | 2026-12-26 | feat(ab_purchase): add batch search, store-scoped returns and notice archiving

- Introduced the notice picker and a separate manually entered batch-number field.

Files changed in this correction:

- ab_purchase/models/notice_batches.py
- ab_purchase/views/ab_product_source_batch.xml

Current changes before commit:

- Search the existing ab_product_source.id as the legacy batch number, or the product code. Use the shared source parser for plain numeric and bracketed IDs, with exact ID matching rather than partial numeric matching.
- Prioritize an eligible exact batch ID before numeric product-code matches and before pagination. Bracketed input selects only that exact ID.
- Return the existing source ID in the picker's Batch Number column and use the canonical source label. Keep company, invoice, positive-stock, bonus and duplicate-selection filtering; the later inferred-store correction restores original store routing.
- Remove the manual-number inputs from purchase, source and notice views, and remove its extension from the submitted-invoice edit whitelist.
- After explicit authorization, remove the unused batch_number field from ab_product_source and its related notice-line field. A standard targeted Odoo upgrade removes the column, index and inherited field metadata; no manual SQL or lifecycle hook is added.
- Preserve archiving rules, stock stages and accounting behavior. The later inferred-store correction supersedes the prior explicit-store first-save fix. No new columns, dependencies, hooks, security configuration or translatable strings. Update the Arabic summary and remove obsolete field references from both translation catalogs while preserving existing msgids and translations.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/CHANGES_SUMMARY_AR.md
- ab_purchase/changelog.d/2026-12-27-legacy-batch-search.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/notice_batches.py
- ab_purchase/models/submitted_edit.py
- ab_purchase/views/ab_product_source_batch.xml (removed)
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_line.xml
- ab_purchase/views/ab_purchase_notice_header.xml
- ab_purchase/views/ab_purchase_notice_line.xml

Verification of the batch-field removal before the later inferred-store correction:

- Upgraded only ab_purchase successfully in the isolated local codex_opening_clean_20261224 database. Confirmed removal of the manual column, its index and all four source/purchase/notice/opening-balance field metadata records.
- Before/after snapshots of all source IDs, purchase and notice source links, stock movements, journal headers and journal amounts are identical across the removal upgrade; results are recorded in /tmp/notice-batch-removal-results.txt.
- Passed 78 ORM checks, including legacy IDs, brackets, numeric code collisions, exact-match priority before pagination, positive-stock filtering, bonus-only stock, scope, permissions, linked invoices, archiving, removal of the manual fields from the registry and removal of manual-number inputs from runtime views.
- Chromium verified legacy ID lookup and the displayed numeric batch, selecting and first-saving both general and invoice-linked notices with the correct source/store links and no stock changes. Evidence is recorded in /tmp/notice-legacy-browser-after-removal.txt; ORM results are recorded in /tmp/notice-legacy-removed-field-results.txt.
- This correction is local to dev-migrate19 and has not been deployed to the remote test server.
