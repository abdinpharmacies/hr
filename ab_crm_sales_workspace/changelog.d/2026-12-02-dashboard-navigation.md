# Dashboard conversation navigation

Latest committed baseline: `55b51a06` | Alhassan Hossny | 2026-12-02 |
`ab_crm_sales_workspace/PERF: add versioned reads and bounded target maintenance`

Current changes before commit:

- Accept `chatter_website_target` alongside `chatter_conversation_id` when opening
  Sales Chatter from an action, preserving the exact website order/Support target
  across the existing employee/PIN login flow.
- Restore an explicitly requested conversation even when it is outside the
  initial inbox page. Preserve the remembered website target on restoration.
- Extract the existing delivery-state mapping into a shared constant without
  changing workspace delivery interpretation.
- Bump the addon version to `19.0.1.44.15`.

Files changed:

- `__manifest__.py`
- `models/workspace.py`
- `static/src/workspace.js`
- `changelog.d/2026-12-02-dashboard-navigation.md`
