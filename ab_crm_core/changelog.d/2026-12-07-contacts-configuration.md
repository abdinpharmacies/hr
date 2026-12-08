# Contacts and CRM configuration — 19.0.3.0.0

Developer: Alhassan Hossny

Baseline inspected: 32d4d30b | Alhassan Hossny | 2026-12-07 | ab_crm_core/FEAT: share CRM customers and channels across companies and branches

Current changes before commit:

- Rename the person model/table to `ab_crm_contacts`, preserve stable UI XML IDs, and show multiple channel identities inside each contact. Hide the separate Identity Links menu.
- Add Configurations with Channel list. Preserve existing access controls and verified identity-linking requirements.
- Require the explicit table/metadata migration before an existing database upgrade; retain both Arabic catalogs and use version `19.0.3.0.0`.

Validation:

- Isolated existing-database migration and targeted upgrade passed; all 6 contact and 14 identity rows retained identical fingerprints.
- 33 workspace regression tests passed, zero failures/errors; menu placement and compiled contact forms passed in English and Arabic (`ar_001`).
- Fresh core installation and the migration-required upgrade guard passed.
- Migration repeat reported already migrated; conflicting schema state was rejected. Python compilation and Arabic catalog format checks passed.
- The local `callcenter` database is installed at `19.0.3.0.0` with the contact migration marker and `ab_crm_contacts` table. Production deployment requires maintenance and the procedure in `tools/crm_contacts/README.md`.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-contacts-configuration.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/core.py`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `views/menus.xml`
- `views/views.xml`
