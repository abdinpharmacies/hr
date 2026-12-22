a7370436 | hager yasser | 2026-12-22 | ab_sales/FEAT: select stock groups by price and expiry in POS

- Added stock-group selection, independent duplicate lines and group-constrained allocation in the preceding commit.

Files changed in reference commit:
- ab_sales/changelog.d/2026-12-22-pos-batch-groups.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_line.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/record_sync.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml

Current changes before commit:

- Bind Duplicate and stock-group selection handlers to the POS component so real OWL click events retain their context.
- Keep the existing price-selection extension interface numeric; preserve the stock group separately so employee-access, contract and promotion extensions do not stringify a group object into the sell-price input.
- Apply automatic alternate-group selection to the newly inserted reactive line, retain its blank quantity, and wait for that exact line when moving keyboard focus.
- Replace the stacked Duplicate label with a compact copy icon beside Delete, with a translated tooltip, accessible name, keyboard focus styling and module-scoped styles.
- Repair object-valued price display text when restoring affected drafts without changing their numeric price or selecting another group automatically.
- Use the selected group when calculating shortage warnings for groups sharing a billed price.

Files changed:
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.scss
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/zz_pos_unavailable_reason_patch.js
- ab_sales/changelog.d/2026-12-22-pos-duplicate-ui-fix.md

Validation:
- Reproduced both reported failures before the fix in Chromium using the original OWL row template and actual employee-access extension methods.
- Passed browser checks with real OWL reactive state/events and employee-access, contract and promotion price hooks: numeric badge selection; blank duplicate quantity; automatic sole alternative; original line unchanged; focus on the new quantity; 1102 invoice total; multiple alternatives; equal-price/different-expiry selection; selected-group shortage calculation; damaged price-text draft recovery; unit conversion; inactive-session rejection; read-only invoices; aligned 32px action buttons in LTR and RTL.
- Upgraded only ab_sales successfully in disposable database codex_pos_duplicate_fix_20261222, with cron/workers disabled and isolated ports 5089/5092.
- Compiled the complete Odoo backend CSS bundle and generated its XML template bundle without errors.
- Exported the ab_sales POT and verified the existing Duplicate translation is reused in both ar and ar_001. Verified the web-client tooltip translation, runtime translated actions, and denied public-user invoice creation in the isolated database.
- Passed JavaScript syntax checks, XML parsing, SCSS compilation, msgfmt --check-format and git diff HEAD --check.
- Browser coverage uses the actual POS row and source methods in a controlled OWL fixture, rather than a logged-in end-to-end sale. No sales or inventory movements were posted.
- Artifacts: /tmp/pos-duplicate-fix/ (browser.cjs, payload.json, pos-before.png, pos-after.png, pos-after-rtl.png, upgrade.log, runtime.log, assets.log).
- No schema, security, dependency or Central protocol changes. No remote deployment, service restart or commit performed.
