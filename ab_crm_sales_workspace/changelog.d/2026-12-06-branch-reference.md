# 19.0.1.44.30 — Simple branch reference data for chatter

Developer: Alhassan Hossny

Previous relevant commit: 5d72d332 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/Perf: the last message/update now sits directly below the name. Unread badges remain below the channel icons without creating a blank line.

Current changes before commit:

- Make Branch Locations a standard editable reference directory like saved replies, using native Odoo import/export and an ordinary Active flag.
- Remove source, public phones, phone verification, review note, reviewer, review timestamp, configuration history and directory key from the ORM model and views.
- Remove the custom CSV wizard, its action/view/menu and access entries. No custom review or activation action remains.
- Keep bilingual names/addresses, region, coordinates, company/store mapping and shared hotline. Hotline defaults to the user-specified 19063.
- Keep the hidden internal revision counter for stale-preview rejection and preserve existing message snapshots, actor/session checks and idempotent sends.
- Update directory lookup, preview, Telegram/WhatsApp sending and branch-details composition to use active references without review/source/phone metadata.
- Include editable fields in import-compatible exports; unchanged re-imports preserve revision. Changed content increments revision without deactivating the reference. Mapping changes and unauthorized configuration remain blocked.
- Simplify the staging CSV and documentation; update both Arabic catalogs for the changed labels without altering unrelated translations.

Validation:

- Eight focused tests passed with zero failures/errors on the isolated local database: native import/roundtrip, removed/default fields, coordinates/company guards, bilingual details, Telegram and WhatsApp sending, stale preview, archived references, replay protection and service-user denial.
- Message approval was mocked in sending regressions to validate payload construction without sending messages.
- The updated 42-row native import/re-import passed with production-name store fixtures and hotline 19063. All import/fixture writes rolled back. File: `/tmp/branch-locations-reference-import.csv`.
- Production schema and public store/company names were inspected read-only during diagnosis. The original eight-column XLSX was incomplete; no source data or production records were changed.
- Logs: `/tmp/crm-branch-reference-final-tests.log`, `/tmp/branch-reference-import-validation.log`, `/tmp/branch-reference-final-validation.log`.
- Both Arabic catalogs pass gettext format checks. Runtime webclient/backend translations and backend asset checks are recorded in the final validation output.
- Existing missing attachment warnings in the validation clone are unrelated. Tests remain development-only in the ignored tests directory; no commits, pushes or production deployment.

Files changed:
- `ab_crm_sales_workspace/models/branch_location.py`
- `ab_crm_sales_workspace/views/branch_location.xml`
- `ab_crm_sales_workspace/security/ir.model.access.csv`
- `ab_crm_sales_workspace/static/src/composer.js`
- `ab_crm_sales_workspace/static/src/composer.xml`
- `ab_crm_sales_workspace/resources/branch_locations.md`
- `ab_crm_sales_workspace/resources/branch_locations_staging.csv`
- `ab_crm_sales_workspace/README.md`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/tests/__init__.py`
- `ab_crm_sales_workspace/tests/test_branch_location_import.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-branch-reference.md`
