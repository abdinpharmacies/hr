# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 309f8f6a | Alhassan Hossny | 2026-11-15 | ab_crm_messaging/feat: add read receipt outbox, animated media and WhatsApp locations

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_crm_messaging/__manifest__.py`
- `ab_crm_messaging/i18n/ar.po`
- `ab_crm_messaging/i18n/ar_001.po`
- `ab_crm_messaging/models/__init__.py`
- `ab_crm_messaging/models/messaging.py`
- `ab_crm_messaging/models/read_receipts.py`
- `ab_crm_messaging/security/ir.model.access.csv`
- `ab_crm_messaging/tests/__init__.py`
- `ab_crm_messaging/tests/test_controller.py`
- `ab_crm_messaging/tests/test_messaging.py`
- `ab_crm_messaging/views/views.xml`
