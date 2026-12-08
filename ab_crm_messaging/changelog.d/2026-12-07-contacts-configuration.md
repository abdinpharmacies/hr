# Contacts and CRM configuration — 19.0.3.0.0

Developer: Alhassan Hossny

Baseline inspected: 8734779d | Alhassan Hossny | 2026-12-07 | ab_crm_messaging/FEAT: route shared CRM messaging by authorized source account

Current changes before commit:

- Move Messaging Accounts into CRM / OMS → Configurations and retire the duplicate channel submenu.
- Point contact access rules and Arabic model references to `ab_crm_contacts`; preserve account isolation and coordinate version `19.0.3.0.0`.

Validation:

- Isolated existing-database migration and targeted upgrade passed; all 6 contact and 14 identity rows retained identical fingerprints.
- 33 workspace regression tests passed, zero failures/errors; menu placement and compiled contact forms passed in English and Arabic (`ar_001`).
- Fresh core installation and the migration-required upgrade guard passed.
- Migration repeat reported already migrated; conflicting schema state was rejected. Python compilation and Arabic catalog format checks passed.
- The local `callcenter` database is installed at `19.0.3.0.0` with the contact migration marker. Production deployment requires maintenance and the procedure in `tools/crm_contacts/README.md`.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-contacts-configuration.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `security/record_rules.xml`
- `views/views.xml`
