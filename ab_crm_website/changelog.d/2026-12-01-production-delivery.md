# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: db083f8d | Alhassan Hossny | 2026-11-26 | ab_crm_website/TEST: keep pending timing and concurrency tests local

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/i18n/ar.po`
- `ab_crm_website/i18n/ar_001.po`
- `ab_crm_website/models/adapter.py`
- `ab_crm_website/models/media.py`
- `ab_crm_website/models/targets.py`
- `ab_crm_website/static/src/reply.js`
- `ab_crm_website/tests/__init__.py`
- `ab_crm_website/tests/contact_group_concurrency.py`
- `ab_crm_website/tests/test_adapter.py`
- `ab_crm_website/tests/test_chat_ux.py`
- `ab_crm_website/tests/test_contact_groups.py`
- `ab_crm_website/tests/test_http.py`
- `ab_crm_website/tests/test_independent_chats.py`
- `ab_crm_website/tests/test_pos.py`
- `ab_crm_website/tests/test_ui.py`
