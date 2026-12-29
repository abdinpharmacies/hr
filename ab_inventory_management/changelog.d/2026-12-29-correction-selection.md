f1a76bfa | erp19 | 2026-12-29 09:45:20 +0000 | ab_inventory_management/ FIX error

- Refresh the Batches action without duplicating its list and form views during upgrades.

Files changed:

- ab_inventory_management/__manifest__.py
- ab_inventory_management/changelog.d/2026-12-29-batch-prices.md
- ab_inventory_management/views/batch_price_views.xml

01476d3d | demo-erp19 | 2026-12-29 13:01:08 +0000 | ab_inventory_management/improve the ui and using json field to build the product price update audit in purchase reports

- Skip batches with missing original conversions during review. Show skipped batch IDs and reasons before submission and include them in the final results.
- Submit valid price and batch unit corrections independently. Roll back each failed batch and keep only skipped batches selected for another review.
- Keep shared input, company and access checks mandatory for the entire selection.

- Use the standard correction fields below product search and above the batch table. Select one or more batches with the same checkboxes and Review selection button.
- Carry the entered reason, price or units into the review. Keep per-store verification for unit corrections and preserve selection across pages.
- Keep saved drafts tied to a single batch. Prevent saving a partial draft for a multiple selection.

Files changed:

- ab_inventory_management/__manifest__.py
- ab_inventory_management/changelog.d/2026-12-29-correction-selection.md
- ab_inventory_management/i18n/ar.po
- ab_inventory_management/i18n/ar_001.po
- ab_inventory_management/models/submission.py
- ab_inventory_management/static/src/correction_form.js
- ab_inventory_management/static/src/correction_form.xml
- ab_inventory_management/views/correction.xml

Verification:

- Tested a single price correction, cross-page price corrections, manual draft save, and two batch unit corrections with store verification in a disposable Odoo database. Confirmed moderator restrictions and rejection of unit changes without store enrollment.
- Verified the module upgrade and both Arabic catalogs with msgfmt --check-format.
- Verified mixed, all-failed and successful submissions, stale balances, access checks and failed draft rollback in an isolated database. The Arabic browser test submitted three batches and retained both skipped IDs.
- Verified the English all-skipped report, mixed submission and filtered list of submitted corrections in the browser.

Current changes before commit:

- Prefill Saved Qty and Pending Qty from each store's current balances. Pending Qty includes both pending stages.
- Keep available quantities editable and use Submit corrections to confirm all counts without a separate Verified checkbox in review.

Files changed:

- ab_inventory_management/changelog.d/2026-12-29-correction-selection.md
- ab_inventory_management/i18n/ar.po
- ab_inventory_management/i18n/ar_001.po
- ab_inventory_management/static/src/correction_form.js
- ab_inventory_management/static/src/correction_form.xml

Verification:

- Tested the review component in Chromium with one and multiple batches, unchanged and edited counts, disabled inputs, combined pending balances, invalid counts and the price-only path.
- Checked both Arabic catalogs with msgfmt --check-format.
