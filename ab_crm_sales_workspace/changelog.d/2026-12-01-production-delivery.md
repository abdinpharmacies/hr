# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 00d2790a | Alhassan Hossny | 2026-11-26 | ab_crm_sales_workspace/TEST: keep pending timing tests local

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/models/branch_location.py`
- `ab_crm_sales_workspace/models/customer_streams.py`
- `ab_crm_sales_workspace/models/invalidation.py`
- `ab_crm_sales_workspace/models/workspace.py`
- `ab_crm_sales_workspace/static/src/feedback.js`
- `ab_crm_sales_workspace/static/src/session_service.js`
- `ab_crm_sales_workspace/static/src/workspace.js`
- `ab_crm_sales_workspace/static/tests/chatter_ui.test.js`
- `ab_crm_sales_workspace/static/tests/composer.test.js`
- `ab_crm_sales_workspace/static/tests/contact_phones.test.js`
- `ab_crm_sales_workspace/static/tests/feedback.test.js`
- `ab_crm_sales_workspace/static/tests/location.test.js`
- `ab_crm_sales_workspace/static/tests/message.test.js`
- `ab_crm_sales_workspace/static/tests/navigation.test.js`
- `ab_crm_sales_workspace/static/tests/notifications.test.js`
- `ab_crm_sales_workspace/static/tests/pos_handoff.test.js`
- `ab_crm_sales_workspace/tests/__init__.py`
- `ab_crm_sales_workspace/tests/auto_link_concurrency.py`
- `ab_crm_sales_workspace/tests/contact_concurrency.py`
- `ab_crm_sales_workspace/tests/customer_lock_concurrency.py`
- `ab_crm_sales_workspace/tests/session_concurrency.py`
- `ab_crm_sales_workspace/tests/test_branch_browser.py`
- `ab_crm_sales_workspace/tests/test_credentials.py`
- `ab_crm_sales_workspace/tests/test_customer_locking.py`
- `ab_crm_sales_workspace/tests/test_pos_handoff.py`
- `ab_crm_sales_workspace/tests/test_pos_runtime.py`
- `ab_crm_sales_workspace/tests/test_workspace.py`
