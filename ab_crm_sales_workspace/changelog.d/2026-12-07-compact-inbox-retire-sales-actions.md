# Compact Inbox and retired sales entry points

Baseline inspected: `c0ecba407776e95374b3e9b57fdb43dc891e6f67`, Alhassan Hossny,
2026-12-06, `ab_crm_sales_workspace/Perf : - Removed unused source, phone,
review/history fields, directory key, and custom import workflow.`

Current changes before commit:

- Remove the redundant Sales Chatter header and top navigation. Place the employee
  name beside Inbox with an accessible icon-only Sign out button. Long names wrap;
  reduce outer padding and retain the loading indicator in the Inbox toolbar.
- Remove Create order/Invoices client handlers, CRM POS action registration,
  location-to-order shortcut, phone chooser and startup action context handling.
- Remove CRM POS customer lookup/linking controls and all handoff RPC endpoints.
  Retain only read-only historical handoff fields and existing website references.
- Explicitly delete installed CRM order/invoice menu entries and client actions on
  upgrade. Do not change native Sales/Accounting modules, invoice actions or records.
- Version `19.0.2.0.5`; retain translated Sign out/Loading labels and add both Arabic
  translations for read-only handoff enforcement.

Validation:

- Targeted addon upgrade and 50 Odoo regression tests passed on the isolated local
  validation database, including removed endpoints/actions, immutable history and
  continued availability of the native invoice action.
- Browser checks in Arabic at 360, 768 and 1440 pixels showed no horizontal overflow,
  full employee-name visibility and a composer within the viewport. English desktop
  layout and actual icon sign-out back to employee login also passed.
- JavaScript dialog/draft regression checks, Python/XML/JS syntax, Arabic catalogs
  and whitespace checks passed. Local database upgrade completed; all 88 CRM/native
  table fingerprints match the fresh pre-upgrade backup. English/Arabic assets
  rebuilt, and the server is left stopped for the user’s PyCharm restart. Production
  is untouched. Backup: `/tmp/crm-callcenter-before-compact-20261207/`.

Files changed:

- `__manifest__.py`
- `README.md`
- `models/pos_handoff.py`
- `views/views.xml`
- `static/src/workspace.js`
- `static/src/workspace.xml`
- `static/src/workspace.scss`
- `static/src/contacts.js`
- `static/src/contacts.xml`
- `static/src/location.js`
- `static/src/location.xml`
- `static/src/pos_handoff.js` (removed)
- `i18n/ar.po`
- `i18n/ar_001.po`
- `tests/test_standalone_access.py` (local development only)
- `changelog.d/2026-12-07-compact-inbox-retire-sales-actions.md`
