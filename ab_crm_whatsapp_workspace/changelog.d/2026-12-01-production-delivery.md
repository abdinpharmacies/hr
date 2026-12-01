# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 5c146cef | Alhassan Hossny | 2026-11-15 | ab_crm_whatsapp_workspace/feat: support animated media and branch location sharing

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_crm_whatsapp_workspace/__manifest__.py`
- `ab_crm_whatsapp_workspace/models/gateway.py`
- `ab_crm_whatsapp_workspace/static/tests/drafts.test.js`
- `ab_crm_whatsapp_workspace/tests/__init__.py`
- `ab_crm_whatsapp_workspace/tests/test_bridge.py`
- `ab_crm_whatsapp_workspace/tests/test_browser.py`
