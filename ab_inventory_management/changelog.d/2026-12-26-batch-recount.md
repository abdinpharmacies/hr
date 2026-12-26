## 91da1a2e5 — Hossam Elsheikh — 2026-12-25

ab_inventory_management/grant all store access to inventory manager

- Allow managers to review corrections across their authorized companies.

Files changed: `security/record_rules.xml`.

## Current changes before commit:

- Track the stock unit correction and each store's verified recount on the existing correction record.
- Stage a signed reduction only for the exact batch and store; exclude it from ordinary Pending Stock.
- Retain original source terms and activate the current revision by store on acknowledgement.

Files changed: `models/__init__.py`, `models/correction.py`, `models/quarantine.py`,
`models/recount.py`, `models/release.py`, `models/stock.py`, `views/correction.xml`,
`i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.
