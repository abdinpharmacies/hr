## 9c6d6a1c0c4f337e065dcdd49711764a9acdfc79 - emadco88 - 2026-12-26

Original commit subject: ab_sales: track batch revisions and add shared master reads

- Track stock batch revisions and support scoped read access for shared master records.

Files changed:
- `models/receiver.py`
- `models/record_sync.py`
- `security/groups_sales.xml`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-26-batch-recount.md`
- `changelog.d/2026-12-26-shared-master-reader.md`

## Current changes before commit:

- Let Sales Stock API Readers see aggregate sellable stock across all active stores without a replica, selected-store, or company filter.
- Keep available zero quantities distinct from unverifiable balances and leave raw inventory and stock posting permissions unchanged.

Files changed:
- `models/receiver.py`
- `STOCK_LEDGER.md`
- `changelog.d/2026-12-27-stock-reader-store-balances.md`
