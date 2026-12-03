496fb97195b3bef5d891538f9848332b3436cf5d | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Preserve the existing synchronization baseline.

Files changed:

- ab_central_sync/workflow.md

Current changes before commit:

- Add a searchable API model picker with business and technical names while preserving stored policy identifiers.
- Filter readable/writable choices by model and existing field protections; clear selections and Assigned Records on model changes.
- Preserve server-side validation and technical-name API compatibility, with no data migration hooks.
- Update English/Arabic labels, module version and usage documentation.

Files changed:

- ab_central_sync/models/gateway_policy.py
- ab_central_sync/views/gateway.xml
- ab_central_sync/__manifest__.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/README.md
- ab_central_sync/workflow.md
- ab_central_sync/API_SETUP.md
