# Manual Abdin customer identification

Baseline inspected: `c0ecba407776e95374b3e9b57fdb43dc891e6f67`, Alhassan Hossny,
2026-12-06, `ab_crm_sales_workspace/Perf : - Removed unused source, phone,
review/history fields, directory key, and custom import workflow.`

Current changes before commit:

- Add empty, paginated catalog search and explicit selection/Save in the chatter.
  Search respects catalog read access, includes archived records, and does not
  filter by default store. No incoming, read-time or background identification.
- Validate exact normalized catalog mobile against verified conversation evidence;
  reject missing evidence, mismatches, stale requests and unconfirmed replacement.
- Reuse the scoped CRM contact or create a minimal contact/identity only on Save.
  Never modify catalog masters, addresses, routing keys, orders or other identities.
  Reject selection changes on shared legacy contacts to prevent propagation.
- Expose derived identification, customer code and Eplus reference on customer,
  identity and conversation views and the chatter. Use the protected audit log for
  actor, timestamp, old/new selection and verified phone evidence.
- Replace the legacy catalog-review form action with read-only identification;
  direct legacy action calls direct staff to the manual chatter workflow.
- Bump to `19.0.1.44.31`, add English and both Arabic labels, and set dialog content
  direction explicitly for Arabic layouts.

Validation:

- Targeted upgrade on isolated `crm_manual_catalog_validation_20261206`, copied
  from the existing local saved-replies validation database; no live DB upgrade.
  HTTP/gevent 5069/5072, workers=0, cron=0; tests used no HTTP and stop-after-init.
- 10 Odoo workflow/access tests passed, 0 failures, 0 errors. Covered empty search,
  cancellation/read-only opening, pagination, duplicates, normalized phones,
  missing/unverified/mismatched evidence, missing code/serial, archived selection,
  replacement, stale selection, service/session/company denial, shared contacts
  and lock contention. Logs: `/tmp/crm_manual_catalog_final_tests.log`.
- Separate real PostgreSQL transactions confirmed concurrent Save rejection and
  stale rejection after the winning transaction committed. Runtime script:
  `/tmp/catalog_runtime_validation.py`; log: `/tmp/crm_catalog_runtime.log`.
- 3 Node dialog tests passed. Both PO catalogs passed `msgfmt --check-format`.
  Installed `ar_001` field and webclient translations passed runtime assertions;
  `ar.po` provides the base Arabic catalog rather than a separate installed locale.
- LTR/RTL web asset compilation passed. Browser checked empty opening, unselected
  results, phone-valid selection and Save in English, and Arabic labels/layout.
  Final Arabic dialog direction was `rtl`, with no horizontal overflow and Save
  disabled on empty opening. Temporary server stopped; 5069/5072 verified free.
- Isolated clone has pre-existing missing filestore images, producing attachment
  warnings; these did not fail workflow tests. Production deployment is separate.
- Development tests stay in the repository's ignored `tests/` area. Runtime
  imports/assets exclude tests; no production package or deployment was made.

Files changed:

- `__manifest__.py`
- `README.md`
- `models/__init__.py`
- `models/catalog_identification.py`
- `static/src/catalog_identification.js`
- `static/src/catalog_identification.xml`
- `views/views.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `tests/__init__.py` (local development only)
- `tests/test_catalog_identification.py` (local development only)
- `tests/test_catalog_dialog.cjs` (local development only)
- `changelog.d/2026-12-06-manual-catalog-identification.md`
