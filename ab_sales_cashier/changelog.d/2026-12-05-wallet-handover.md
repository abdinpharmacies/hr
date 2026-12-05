Current changes before commit:

- Provide Central wallet configuration and online treasury instead of a second operational cashier. Authorize the enrolled key, store, employee and dedicated handover permission.
- Reconcile split memberships with independently received paid/refunded documents. Conceal blind balances before the immutable per-wallet declarations are confirmed.
- Track custody, receipt, partial bank deposits, Finance-approved expenses and one-time carry-forward to the next drawer period.
- Validated fresh Central installation and targeted upgrade, Arabic UI, denied credentials and stores, duplicate payment exclusion, bank/expense authorization and recovery with a real branch HTTP client.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__init__.py
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-wallet-handover.md
- ab_sales_cashier/controllers/__init__.py
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/security/handover_groups.xml
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/views/wallet_handover.xml

89711acf2 | emadco88 | 2026-12-05 | ab_sales_cashier/ Use the active company for wallet balances and cash counts

- Scope native cashier balances and counts to the active company.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-store-scope.md
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/security/record_rules.xml
