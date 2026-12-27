d6da1303 | hager yasser | 2026-12-27 | fix(ab_purchase): remove unused separate store field from purchase notices

- Removed the independent notice-store definition while preserving the original delegated journal store and automatic return-store inference.

Current changes before commit:

- Restore the standard source_id Many2one dropdown in purchase notice lines instead of opening the custom Choose a return batch dialog. Reuse the existing source name_search for legacy batch IDs, product codes, barcodes and product names, without changing the shared source model.
- Apply the existing positive-returnable-stock domain before dropdown limits, preserving invoice scope, bonus-only batches and duplicate exclusion. Existing selected sources remain readable. Prevent creating new stock sources from this selection field.
- Remove the unused module-scoped picker JavaScript/template, their asset declarations and their dedicated paginated ORM endpoint. Keep shared availability helpers, Get All Lines, stock-store inference, posting, supplier rules, permission checks and archive restrictions unchanged.
- Add a translated inline search hint to both notice views and both Arabic catalogs. Preserve existing msgids. Bump ab_purchase to 19.0.1.0.7 and update the Arabic summary. No schema, security, dependency or hook changes.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/models/notice_batches.py
- ab_purchase/views/ab_purchase_notice_header.xml
- ab_purchase/views/ab_purchase_notice_line.xml
- ab_purchase/static/lib/notice_batches/picker.js (removed)
- ab_purchase/static/src_notice_batches/picker.xml (removed)
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/CHANGES_SUMMARY_AR.md
- ab_purchase/changelog.d/2026-12-27-inline-notice-search.md

Verification:

- Upgraded only ab_purchase successfully on isolated local database codex_opening_clean_20261224 using ports 5069/5072 with workers=0 and max-cron-threads=0.
- Passed 55 rollback-only ORM checks using the actual computed line domain and source name_search: numeric/bracketed IDs, product code, barcode, name, numeric-code collision priority, dropdown limit, zero stock, bonus-only stock, duplicate selection, invoice restrictions, original store inference, cross-supplier general returns, access denial, standard first saves without stock posting and archive guards. The expanded audit also covers fresh stock validation after selection, depleted existing lines, quantity limits, direct supplier/source writes, standard Search More, Get All Lines and company boundaries. Evidence: /tmp/notice-inline-search-audit-results.txt; test driver: /tmp/notice_inline_search_audit_checks.py.
- Runtime view checks confirm the standard domain-backed field and translated hint in both embedded and standalone forms. Exported /tmp/ab_purchase-inline-search.pot before appending translations; both catalogs pass msgfmt --check-format. Python/XML syntax and git diff whitespace checks pass.
- No connected browser was available (the iab provider returned Browser is not available), so no click-through browser test was performed in this round. Earlier browser tests in historical logs apply to the removed dialog.
- Changes remain local and uncommitted on dev-migrate19. No remote upgrade, deployment or data changes were performed. Deploy with the normal module upgrade and assets regeneration, then reload open pages.

Follow-up code audit:

- Traced each retained helper to its callers, field compute registration, workflow override or ORM constraint. No active Python, XML or JavaScript references remain to the removed picker, templates, assets or paginated endpoint.
- Confirmed imports are used and all declared asset files exist. Compared against bc6a8755: active remains the only new explicit notice field; security files and submitted-edit code are unchanged.
- No additional runtime code changes were needed after this audit. Existing translations for the removed UI remain in the catalogs to preserve msgids, as required by repository translation policy; they do not register or display the removed UI.
