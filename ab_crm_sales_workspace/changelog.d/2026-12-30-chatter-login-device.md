# Sales Chatter login device identity

f6b49807 | Alhassan Hossny | 2026-12-30 | ab_crm_sales_workspace/FIX: remove browser UUID from chatter login

- Send only the employee profile and PIN from both Sales Chatter login entry points.
- Derive the device identity from the active Odoo browser session on the server, while keeping the employee PIN check, server token and same-session replacement.

Files changed:
- `models/session.py`
- `static/src/branch_widget.js`
- `static/src/workspace.js`

Validation:

- Targeted local `callcenter19` upgrade passed on ports 5069 and 5072 with no module errors.
- Local rollback-only login check passed: invalid PIN rejected, valid PIN accepted, and a second login from the same Odoo session closed the first.

Previous relevant commit: 32127650 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: restore legacy administrator chatter login

- Restored administrator access to the employee and PIN login while excluding dedicated messaging service users.

Files changed:
- `STANDALONE_ACCESS.md`
- `__manifest__.py`
- `changelog.d/2026-12-06-admin-chatter-login.md`
- `models/session.py`
