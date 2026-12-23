43911006 | emadco88 | 2026-12-18 | ab_eplus_replication modules

- Added the ePlus purchase-bill and supplier-return import routines.

Files changed:

- ab_eplus_replication_purchase/models/ab_eplus_replication_check.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_g_purchase_returns.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_purchase_header.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_purchase_line.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_purchase_returns.py

Verification:

- Upgraded the addon on an isolated copy of `erp19`. Running cron 97 twice preserved operator edits and did not create duplicates, inventory movements, opening balances, or posted entries.
- Verified that an authorized user can submit a purchase and a linked return with the existing workflow; unauthorized purchases and returns without a stock source are blocked.

Current changes before commit:

- Import a new bill and all its lines together in PrePending. Leave existing bills and their lines untouched.
- Keep new returns Pending. Use the original purchase line for an invoice-linked return; for general returns, retain the ePlus item and quantity details for manual batch selection without creating an opening balance.
- Leave submission to existing Odoo actions. Skip already imported external references and log deferred documents for review.

Files changed:

- ab_eplus_replication_purchase/changelog.d/2026-12-23-draft-only-import.md
- ab_eplus_replication_purchase/models/ab_eplus_replication_check.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_g_purchase_returns.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_purchase_header.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_purchase_line.py
- ab_eplus_replication_purchase/models/ab_eplus_replication_purchase_returns.py
