# Shared CRM workspace

Baseline inspected: c0ecba407776e95374b3e9b57fdb43dc891e6f67 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/Perf : - Removed unused source, phone, review/history fields, directory key, and custom import workflow. - Kept branch names, addresses, coordinates, region, hotline 19063, company/store links, and Active. - Preserved chatter permissions and duplicate/stale-send protection.

Current changes before commit:

- Share contacts, conversations and inbox state across Odoo company switches; retain employee/browser isolation, native destination-store permissions and manual catalog selection. Migrate legacy draft keys and persist browser drafts per user/tab/employee.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/2026-12-06-manual-catalog-identification.md`
- `changelog.d/2026-12-07-shared-workspace.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/alerts.py`
- `models/branch_location.py`
- `models/catalog_identification.py`
- `models/contact_phones.py`
- `models/customer_streams.py`
- `models/directory.py`
- `models/invalidation.py`
- `models/orders.py`
- `models/pos_handoff.py`
- `models/read_index.py`
- `models/request_cache.py`
- `models/saved_reply.py`
- `models/session.py`
- `models/telegram_setup.py`
- `models/workspace.py`
- `security/record_rules.xml`
- `static/src/catalog_identification.js`
- `static/src/catalog_identification.xml`
- `static/src/chat_controls.js`
- `static/src/contacts.js`
- `static/src/contacts.xml`
- `static/src/login.xml`
- `static/src/pos_handoff.js`
- `static/src/session_service.js`
- `static/src/shared_drafts.js`
- `static/src/workspace.js`
- `views/branch_location.xml`
- `views/saved_reply.xml`
- `views/views.xml`
