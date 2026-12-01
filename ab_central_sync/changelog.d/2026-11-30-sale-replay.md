0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Added central replay of branch sales and validation of synchronized bill fields.

Current changes before commit:

- Identify the employee and store when a central POS access profile is missing.
- Accept branch bills with an empty doctor field when central has no doctor module. A populated field that central cannot store produces a recorded rejection during replay.

Files changed:

- ab_central_sync/controllers/main.py
- ab_central_sync/models/sales.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/changelog.d/2026-11-30-sale-replay.md
