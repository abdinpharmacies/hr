# Search selected conversation phone

Baseline inspected: `c0ecba407776e95374b3e9b57fdb43dc891e6f67`, Alhassan Hossny,
2026-12-06, `ab_crm_sales_workspace/Perf : - Removed unused source, phone,
review/history fields, directory key, and custom import workflow.`

Current changes before commit:

- Pass the selected conversation’s displayed phone (falling back to its raw phone)
  to the existing customer dialog and search it when the dialog opens.
- Keep manual search available and leave the dialog empty if no phone is available.
- Do not select, link or save a customer automatically; preserve explicit Save.
- Keep the Inbox icon and chatter layout unchanged; bump to `19.0.2.0.4`.
- Verify initial phone search, empty-phone behavior, explicit selection/Save and
  Inbox selection guards with the existing development dialog tests.
- Rebuild local generated assets only; no customer-data or production changes.

Files changed:

- `__manifest__.py`
- `README.md`
- `static/src/catalog_identification.js`
- `tests/test_catalog_dialog.cjs` (local development only)
- `changelog.d/2026-12-07-inbox-customer-phone-search.md`
