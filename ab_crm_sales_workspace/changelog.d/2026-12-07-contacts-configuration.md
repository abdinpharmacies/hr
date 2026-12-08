# Contacts and CRM configuration — 19.0.3.0.0

Developer: Alhassan Hossny

Baseline inspected: 51057c6b | Alhassan Hossny | 2026-12-07 | ab_crm_sales_workspace/FEAT: introduce shared chatter with manual customer selection and responsive navigation

Current changes before commit:

- Move Saved replies and Branch Locations into CRM / OMS → Configurations with existing manager permissions.
- Use `ab_crm_contacts` throughout contact search, identification, phone records, streams, orders, read indexes and invalidation. Preserve `customer_id` relation names and existing verification controls.
- Update inherited views and both Arabic catalogs; coordinate version `19.0.3.0.0`.
- Remove obsolete XML ID deletions that emitted missing-record tracebacks on each upgrade.
- Correct the contact backfill command and current WhatsApp ownership description in the Sales Chatter README.

Validation:

- Isolated existing-database migration and targeted upgrade passed; all 6 contact and 14 identity rows retained identical fingerprints.
- 33 workspace regression tests passed, zero failures/errors; menu placement and compiled contact forms passed in English and Arabic (`ar_001`).
- Fresh core installation and the migration-required upgrade guard passed.
- Migration repeat reported already migrated; conflicting schema state was rejected. Python compilation and Arabic catalog format checks passed.
- The running local `callcenter` database received a targeted `ab_crm_sales_workspace` upgrade on 2026-12-08, together with `ab_product` and `ab_sales`; its validation log had no view context warnings or missing XML ID traces. Production was not upgraded. Deployment requires maintenance and the procedure in `tools/crm_contacts/README.md`.

Files changed:

- `__manifest__.py`
- `README.md`
- `changelog.d/2026-12-07-contacts-configuration.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/catalog_identification.py`
- `models/contact_phones.py`
- `models/customer_streams.py`
- `models/directory.py`
- `models/invalidation.py`
- `models/orders.py`
- `models/pos_handoff.py`
- `models/read_index.py`
- `models/workspace.py`
- `views/branch_location.xml`
- `views/saved_reply.xml`
- `views/views.xml`
