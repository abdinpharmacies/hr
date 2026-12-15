1969bf5a | Hossam Elsheikh | 2026-12-14 | ab_transfer/ UPD show partially released purchase receipts and invoice dates in pending stock

- Lists released purchase receipts with invoice dates.

Files changed:

- ab_transfer/changelog.d/2026-12-14-partial-purchase-receipts.md
- ab_transfer/models/workflow.py

Current changes before commit:

- Accept returns on explicitly configured Central routes and keep inbound stock pending at Main until authorized receipt.
- Confirm a full receipt from the Central transfer form and keep repeated dispatch or receipt from duplicating ledger movements.
- Provide store-scoped invoice numbers for backfilling historical Branch receipts.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-receipt-returns.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
- ab_transfer/views/transfer.xml

Verified in an isolated Odoo 19 database: targeted upgrade, authorized routing
and receiving, pending stock exclusion, duplicate dispatch and receipt,
cancellation, and the Arabic receipt form.
