23e961fb004ceee6ffcadf1702861a7db7e14540 | Hossam Elsheikh | 2026-12-23 | ab_sales_cashier/collect_to_ids replication

- Replicate cashier transfer destinations when requested by the scheduled action and resolve the links by account reference.

Files changed:
- `changelog.d/2026-12-23-collect-to-replication.md`
- `models/journal.py`
- `models/journal_workflow.py`
- `models/wallet_replication.py`

Current changes before commit:

- Display Transfer Destinations as read-only tags on Cash and Wallet rows in the Branch Cashier Accounts list.

Files changed:
- `views/wallet_handover.xml`
- `changelog.d/2026-12-23-branch-cashier-destination-column.md`

Validation:
- Upgraded the module on an isolated Branch database and verified read-only destination tags in Chrome in English and Arabic.
