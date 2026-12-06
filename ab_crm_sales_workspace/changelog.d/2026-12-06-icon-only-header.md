# 19.0.1.44.26 — Icon-only website chatter header

Developer: Alhassan Hossny

Previous relevant commit: c78ad066 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: distinguish and enlarge channel icons

Current changes before commit:

- Hide the Orders and Support text beside the website chatter header icons using the existing Bootstrap visually-hidden utility.
- Retain those translated labels for assistive technology and preserve icon size, color and layout.
- Increment the addon patch version. No source translation strings or backend behavior changed.

Validation:

- All three workspace extensions applied; both labels use the visually-hidden utility and the icon is retained.
- Targeted isolated upgrade succeeded at version `19.0.1.44.26`; backend XML/JavaScript and LTR/RTL CSS bundles compiled without errors.
- Logs: `/tmp/crm-inbox-icons-labels-upgrade.log` and `/tmp/crm-inbox-icons-labels-assets.log`. Whitespace checks passed.
- Existing Arabic translations are unchanged. No production deployment performed.

Files changed:
- `ab_crm_sales_workspace/static/src/chat_controls.xml`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-icon-only-header.md`
