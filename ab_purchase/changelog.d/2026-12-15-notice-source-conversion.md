a4a9244c | hager yasser | 2026-12-14 | ab_purchase/FIX:  prevent singleton error on empty notice lines

- Keep blank notice lines readable before a purchase source is selected.

Files changed:

- ab_purchase/changelog.d/2026-12-14-notice-line-availability.md
- ab_purchase/models/ab_purchase_notice_line.py

Current changes before commit:

- Validate positive, finite recorded batch factors before converting purchase quantities. Report the affected source with an actionable validation message instead of a decimal division error; reject nonfinite quantities before Decimal arithmetic.
- Exclude sources with missing product/unit or nonpositive recorded factors from notice selection, including notices without an invoice. Preserve valid invoice-free notices and existing invoice-specific restrictions.
- Build each line's source domain independently with Odoo 19 Domain objects and refresh it when selected sources change.
- Show zero available quantity for malformed sources so existing notice lines remain readable for correction. Preserve recorded factors without guessing historical stock conversions or modifying production records.
- Add the validation translation to both Arabic catalogs using the exported module POT.

Files changed:

- ab_purchase/changelog.d/2026-12-15-notice-source-conversion.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/purchase_unit.py

Verification:

- Rollback-only regression reproduces decimal 0/0 on an in-memory malformed source; zero and negative values in each required factor now produce ValidationError before conversion while availability remains readable.
- Valid notices with and without an invoice pass stock validation. Source-domain checks cover independent invoice filters and valid source selection; unauthorized notice submission remains denied.
- Invoice-free inventory submission creates the correct negative physical quantity. Full accounting submission reaches existing test-database account-posting restrictions; its stock/status changes roll back. Accounting permissions were not changed.
- Arabic validation differs from English at runtime. Both catalogs pass msgfmt --check-format; Python syntax and diff whitespace checks pass.
- Targeted ab_purchase upgrade on migrate19_worktree_test_20261129 exits 0 with isolated ports. Existing unrelated registry/filestore/schema warnings remain.
- Development records: /tmp/notice_basis_check.py, /tmp/notice_basis_results.txt and /tmp/notice_basis_verified_upgrade.log. Fixtures are rolled back; no tests are shipped in the addon.
- No schema, dependency, hook, security or production data changes; no production deployment.
