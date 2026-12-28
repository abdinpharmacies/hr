edb59ba5 | hager yasser | 2026-12-27 | fix(ab_purchase): complete Arabic UI translations

- Added the initial 343 missing translations per Arabic catalog and repaired inherited field references.

Current changes before commit:

- Add 160 further Arabic translations to each catalog since edb59ba5 for purchase menus, invoice and notice fields, supplier claims, reports, statuses, validation messages, and view titles, including shared screens reached from the purchase app.
- Cover all 486 current terms exported from Odoo 19 while preserving all 501 message IDs committed in edb59ba5, including older messages no longer exported. Each catalog now contains 661 entries.
- Align current references with the export and include the original field references used by Odoo for inherited purchase labels, so quantity, prices, bonus, expiry, and taxes display in Arabic at runtime.
- Use consistent approval terminology in submitted-invoice messages and correct the Internal Type label. Maintain identical translations for ar and ar_001 with their respective language headers.
- Translate tax choices, supplier and product configuration screens, pending-inventory controls, activity statuses, and advanced field selectors through exact references in the purchase catalogs.
- Make dynamic validation messages extractable without losing invoice numbers, balances, supplier names, or error details. Translate report headings, report titles, the row-limit warning, and Excel worksheet names.
- Resolve purchase and claim document prefixes at display time and cache their titles per language. Provide explicit graph and pivot titles with the same default fields as the generated views.
- Return a localized report-action title without modifying the shared report definition during export.
- The admin follow-up adds 40 entries and repairs references for 50 terms from optional archive, future-accounting, replication, and inventory extensions. Translate Future, Attachments, their table headings and optional columns, Confirm Replication, archive controls, and To Main/To Store in the existing purchase catalogs; no dependency or security definitions change.

Files changed:

- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_je_header_delegate_common.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models_accounting/ab_accounting_je_inherit.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py
- ab_purchase/models_accounting/ab_purchase_claim.py
- ab_purchase/models_accounting/ab_purchase_report_wizard.py
- ab_purchase/models_accounting/export_xlsx.py
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/changelog.d/2026-12-27-arabic-translations.md

Verification:

- Exported /tmp/ab_purchase-ar-fix.pot from the isolated local codex_opening_clean_20261224 database before editing.
- Both catalogs pass msgfmt --check-format. Checked exported-term coverage, preserved message IDs, unique entries, matching Arabic catalogs, placeholders, and HTML structure.
- Targeted ab_purchase upgrade passed on that isolated database. A temporary addons path excluded an unrelated invalid backup directory that blocked the initial upgrade attempt; no project directories were moved or renamed.
- Passed 18 runtime checks for English versus Arabic actions and menus, inherited and local field labels, the translated Submit button, a Python validation message, and a frontend dialog translation. Evidence: /tmp/purchase-ar-fix/runtime-results.json.
- The full audit found no untranslated visible UI terms across 73 effective views, 535 fields, 28 menus, and 21 actions. It covers tabs, labels, placeholders, confirmations, tooltips, dropdown choices, optional fields, filters, and measures. Generated search-container technical metadata and computed fields unavailable to filters are excluded from visible-control checks. Evidence: /tmp/purchase-ui-audit/audit-results.json.
- Chromium visited all 21 purchase-menu screens and their visible tabs, covering 56 browser states with no English control labels or JavaScript errors. The price-confirmation dialog's title, column headings, and buttons also passed. Evidence: /tmp/purchase-ui-audit/browser-results.json and /tmp/purchase-ui-audit/dialog-results.json.
- Eight rollback-only regression checks passed for Arabic and English report headings, rendered HTML and Excel output, the row-limit warning, report-action title behavior, formatted supplier validation errors, document-title language caching, and literal translation calls. Evidence: /tmp/purchase-ui-audit/report-results.json. Python and XML parsing, placeholder matching, HTML structure, and git diff checks pass.
- Browser verification used only the isolated test database. Its administrator language was temporarily set to Arabic and restored after the initial review. The initial temporary server was stopped. Stored product, supplier, company, and user names remain business data in their existing language.
- The previous 53-module test database did not include all optional purchase extensions. The follow-up used isolated copies of abdin_replica_migrate19 (80 installed modules) and migrate19 (79), authenticated as their existing Administrator accounts. The normal-admin audit covers 77 effective views and 583 fields with no remaining English control terms after translations load.
- Reviewed 22 purchase-menu screens one by one across 153 browser states, including saved notices and inventory, all visible notebook tabs, table headings, optional-column menus, mixed Arabic/English text, and input captions. No untranslated control fragments or JavaScript errors were found in these states. Evidence: /tmp/purchase-admin-audit/review.md and both browser-results.json files under that directory.
- The populated-copy browser pass blocked web_save requests. No source database, posted document, inventory quantity, or permissions were changed by this review. The test copies had missing standard XML IDs for six already-existing product-source fields; their normal framework references were restored only in those copies to verify the corresponding catalog entries. No columns or field definitions were added. An existing installation with the same missing references needs normal metadata registration through its owning module upgrade.
- The Archive list is verified in the browser. Its empty form cannot be opened under normal admin create rights; its two tabs and notice-line table pass read-only effective-view translation checks. Automatic approval review rejected switching the browser to system-administrator mode because session elevation was not explicitly authorized. That visual check remains pending user approval; no elevation was executed.
- Changes remain local and uncommitted on dev-migrate19. No remote deployment or source database upgrade was performed.
