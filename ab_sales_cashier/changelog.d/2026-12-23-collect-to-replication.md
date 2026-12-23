423a5fe836d33881b933502ef67fcb0d3261f742 | Hossam Elsheikh | 2026-12-23 | ab_sales_cashier/ Configure Transfer Destinations on Cash and Wallet rows in Central’s Cashier Accounts.

- Show the first handover transfer row immediately and restrict the choices to eligible Treasury destinations for each source account.

Files changed:
- `changelog.d/2026-12-22-handover-transfer-destinations.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/journal_workflow.py`
- `static/src/cashier/drawer_dialog.js`
- `static/src/cashier/drawer_dialog.xml`

Current changes before commit:

- Replicate `collect_to_ids` when the scheduled action requests it. Resolve the links by cashier account reference after importing the account records.
- Allow all eligible Treasury accounts when Central clears the list. Keep a configured list restricted if Branch cannot resolve any of its destinations.

Files changed:
- `models/journal.py`
- `models/journal_workflow.py`
- `models/wallet_replication.py`
- `changelog.d/2026-12-23-collect-to-replication.md`

Validation:
- Upgraded `ab_sales_cashier` in an isolated Branch database. Used a local Central JSON-2 endpoint to verify paged and targeted replication with different account IDs, link changes and clearing, and calls that omit the field.
- Verified that a filtered Central response preserves destination restrictions and that link changes roll back when replication fails.
