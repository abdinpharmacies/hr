# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: a9e8265a | Hossam Elsheikh | 2026-08-10 | muk_web_refresh/FIX: Simplify muk_web_refresh To Manual Refresh

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `muk_web_refresh/__manifest__.py`
- `muk_web_refresh/static/tests/refresh.test.js`
