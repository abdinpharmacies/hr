Current changes before commit:

- Use ordinary wallet replication, preserve payment references, and offer active global or store-assigned wallets without a separate download.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-ordinary-wallet-replication.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/split_payment.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/models/wallet_replication.py
- ab_sales_cashier/views/wallet_handover.xml

0ab813d68 | emadco88 | 2026-12-05 | ab_sales_cashier: document how Branch caches global wallets per store

- ab_sales_cashier: document how Branch caches global wallets per store.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-05-global-wallets.md
