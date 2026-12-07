# Inbox customer selection action

Baseline inspected: `c0ecba407776e95374b3e9b57fdb43dc891e6f67`, Alhassan Hossny,
2026-12-06, `ab_crm_sales_workspace/Perf : - Removed unused source, phone,
review/history fields, directory key, and custom import workflow.`

Current changes before commit:

- Move Select Abdin customer to a compact address-card icon alongside the Inbox
  action buttons, before Refresh, with a translated tooltip and accessible label.
- Enable it only for a selected conversation in an authenticated, idle workspace;
  reject invocation while navigation or another operation is running.
- Remove the catalog-selection button and identification block previously inserted
  into the chatter heading. Further chatter-panel additions require user confirmation.
- Preserve the existing explicit selection dialog and Save workflow, English label
  and both Arabic translations. Bump the workspace version to `19.0.2.0.3`.
- Verify selection-state guards and existing dialog behavior with development tests;
  validate the Inbox XML insertion and rebuild local generated assets.

Files changed:

- `__manifest__.py`
- `README.md`
- `static/src/catalog_identification.js`
- `static/src/catalog_identification.xml`
- `tests/test_catalog_dialog.cjs` (local development only)
- `changelog.d/2026-12-07-inbox-customer-action.md`
