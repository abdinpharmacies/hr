# 19.0.1.44.27 — Show the header phone below the name only

Developer: Alhassan Hossny

Previous relevant commit: d2dd5e1a | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: hide labels beside header icons

Current changes before commit:

- Remove a matching appended phone from the chatter header title when the separate phone line is present below it.
- Match the existing name/phone separator and known phone values, ignoring phone formatting. Preserve unrelated name suffixes and names when no separate phone line exists.
- Keep stored names, Inbox entries, contact editing and the lower phone line unchanged.
- Increment the addon patch version. No backend or translation strings changed.

Validation:

- Eleven getter cases passed: English/Arabic/mixed names, formatted phones, contact phones, unrelated suffixes, missing details and absent lower phone line.
- Six rendered LTR/RTL cases passed: name alone in the title and phone exactly once below it, with LTR phone isolation.
- All workspace extensions applied; targeted isolated upgrade and backend XML/JavaScript/LTR/RTL asset compilation passed at `19.0.1.44.27`.
- Logs: `/tmp/crm-header-phone-upgrade.log` and `/tmp/crm-header-phone-assets.log`. Whitespace checks passed. No production deployment performed.

Files changed:
- `ab_crm_sales_workspace/static/src/workspace.js`
- `ab_crm_sales_workspace/static/src/workspace.xml`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-header-phone-once.md`
