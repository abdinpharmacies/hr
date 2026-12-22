05fd6f34 | demo-erp19 | 2026-12-10 | Receive Branch sales, stock, and cashier records independently

- Receive cashier journals using the Branch record identity.

Files changed (cashier receipt):

- ab_sales_cashier/models/journal_mirror.py

Current changes before commit:

- Record and post new validated opening and handover entries with their original lines on receipt; keep handover reconciliation separate.
- Store valid payments or refunds as drafts with their lines while waiting for the source document. On a matching retry, settle the document and post the same record once.
- Retain existing staged receipt handling without retroactively posting previously reviewed handovers.

Files changed:

- ab_sales_cashier/README.md
- ab_sales_cashier/changelog.d/2026-12-21-cashier-receipt-posting.md
- ab_sales_cashier/models/journal_mirror.py
