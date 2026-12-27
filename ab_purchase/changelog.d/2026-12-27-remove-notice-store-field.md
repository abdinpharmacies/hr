86a5ccd7 | hager yasser | 2026-12-27 | fix(ab_purchase): search by existing batch number and restore automatic store selection for returns

- Restored automatic return-store inference and legacy source-ID search; the separate notice-store field definition still existed at this commit.

Current changes before commit:

- After explicit carrot authorization, remove the independent store_id field definition from ab_purchase_notice_header and remove its write guard. Keep the draft-line guard for invoice changes and translate its invoice-only message in ar.po and ar_001.po without replacing existing msgids.
- Preserve the original delegated store_id field from ab_accounting_je_header through je_header_id. It existed before the independent notice-store definition and remains a nonstored inherited field. Preserve invoice, inventory and journal store fields and values.
- Keep the original inferred return-store workflow, legacy batch/code search, availability filtering, archive guards, posting and permissions unchanged. No module dependency, hook, migration, security or shared component changes.
- Correct the Arabic summary: active is the only remaining newly added notice-table column relative to the original baseline. The unused independent notice-store column is removed from the isolated local test database.

Files changed:

- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/notice_batches.py
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/CHANGES_SUMMARY_AR.md
- ab_purchase/changelog.d/2026-12-27-remove-notice-store-field.md

Verification and existing-development-database cleanup:

- Upgraded only the requested ab_purchase target on codex_opening_clean_20261224 with workers=0, max-cron-threads=0 and ports 5069/5072. The upgrade correctly restored the inherited nonstored journal relation but retained the unused physical column because a delegated field with the same name still exists.
- On that isolated development database only, verified the exact database and inherited-field properties, then removed the orphan ab_purchase_notice_header.store_id column with a single bounded DROP COLUMN without CASCADE. The cleanup is not shipped as a migration or hook. An existing database that previously installed the independent field needs this separate authorized cleanup to remove the physical column; a normal upgrade alone may leave it unused. Never remove ab_accounting_je_header.store_id or the original inherited-field metadata.
- Repeated the target upgrade and confirmed that it does not recreate the removed column. Before/after snapshots match for all source identities, purchase source links and original invoice stores, notice headers and lines, inventory movements, journal headers and journal lines. Evidence: /tmp/notice-store-schema-verification.txt.
- Passed 56 rollback-only ORM checks, including general and invoice-linked return posting without a notice-store column, inferred store and stock stage, supplier accounting, legacy batch/code search, pagination, availability, permissions and company scope, archive guards, invoice-edit boundaries, delegated store preservation and runtime Arabic translation. Evidence: /tmp/notice-store-removed-checks-results.txt.
- Exported /tmp/ab_purchase-notice-store-removal.pot from Odoo 19 before updating the Arabic catalogs. Both catalogs pass msgfmt --check-format; existing messages and the valid Store reference for the inherited journal field are preserved.
- Chromium verified existing batch-number lookup and first save of general and invoice-linked notices after physical column deletion, with no store selector or store value in the save payload, correct inferred movement stores and no stock changes during draft saves. Evidence: /tmp/notice-store-removed-browser-results.txt. The temporary test server was stopped.
- Runtime posting verification covers Legacy. Native posting and remote servers were not exercised. All code changes remain local to dev-migrate19; no commit or deployment was performed in this task.
