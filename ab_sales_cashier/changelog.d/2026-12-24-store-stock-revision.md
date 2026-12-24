6f14b865dfb216323e885b8e3fd93073317edf30 | Hossam Elsheikh | 2026-12-23 | ab_sales_cashier/ Configure Transfer Destinations on Cash and Wallet rows in Central’s Cashier Accounts.

- Clarify where to configure cashier-account transfer destinations.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-22-handover-transfer-destinations.md
- ab_sales_cashier/views/wallet_handover.xml

Current changes before commit:

- Use the shared stock revision record for Central cashier journals and treasury transfers without rewriting the store record.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-24-store-stock-revision.md
- ab_sales_cashier/models/journal_mirror.py
