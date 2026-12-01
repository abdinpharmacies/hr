0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Added authenticated branch requests on central.

Current changes before commit:

- Return a specific reason when an authenticated branch uses a different account from the replica’s designated purchase receipt API user.

Files changed:

- ab_central_sync/controllers/main.py
- ab_central_sync/changelog.d/2026-11-30-receipt-account.md
