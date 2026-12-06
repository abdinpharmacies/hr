Current changes before commit:

- Native stores use online handover automatically and reuse an existing drawer. Historical drawers must be reconciled before first use.
- Block sales and refunds without an eligible replicated wallet and remove the native cash tender and closing fallback.
- Preserve the E-Plus close flow and historical count records.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-online-native-drawers.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/models/split_payment.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/views/native_inventory.xml
- ab_sales_cashier/views/wallet_handover.xml

20bca1b4c | emadco88 | 2026-12-06 | ab_sales_cashier: replace wallet downloads with replication and allow global wallets

- Replicate wallets and offer global wallets to eligible cashiers.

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
