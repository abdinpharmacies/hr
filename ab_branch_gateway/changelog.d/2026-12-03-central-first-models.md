Initial implementation (uncommitted) | hagerYasser | 2026-12-01 | Branch model gateway

Current changes before commit:

- Queue master creation/updates before Central save; replicate local copies only when enabled.
- Add scoped form/POS handlers, stable retry identities, owner-checked status and explicit pending states.
- Isolate model connection and recovery from Inventory while retaining its encrypted-key adapter.
- Preserve legacy requests, failed local edits, atomic JSON export and posted-journal safety.
- Add model-only recovery actions and maintain both Arabic catalogs.

Files changed:

- ab_branch_gateway/__manifest__.py
- ab_branch_gateway/models/__init__.py
- ab_branch_gateway/models/capture.py
- ab_branch_gateway/models/doctor.py
- ab_branch_gateway/models/customer.py
- ab_branch_gateway/models/gateway.py
- ab_branch_gateway/models/submission.py
- ab_branch_gateway/static/src/central_master.js
- ab_branch_gateway/views/gateway.xml
- ab_branch_gateway/i18n/ar.po
- ab_branch_gateway/i18n/ar_001.po
- ab_branch_gateway/README.md
