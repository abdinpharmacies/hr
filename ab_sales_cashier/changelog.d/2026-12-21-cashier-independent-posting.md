05fd6f34 | demo-erp19 | 2026-12-10 | Receive Branch sales, stock, and cashier records independently

- Receive cashier journal lines under the original Branch record identity.

Files changed (cashier receipt):

- ab_sales_cashier/models/journal_mirror.py

Current changes before commit:

- Post valid payment and refund lines once on receipt, even if the source sale or return has not arrived. Keep source verification separate from ledger posting.
- Compute optional sale and return integer IDs from verified Central references. Preserve existing IDs, remove the two foreign keys, and retain duplicate settlement protection.
- On a matching retry, link and settle the source document without posting the journal again. Record mismatches without settling the document.

Files changed:

- ab_sales_cashier/README.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-21-cashier-independent-posting.md
- ab_sales_cashier/migrations/19.0.5.2.0/pre-migrate.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py
