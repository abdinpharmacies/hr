Current changes before commit:

- Show only pending returns with an accessible same-store original sale, including matching legacy returns. Filter before the queue limit.
- Keep E-Plus returns outside the native cash wallet; opening their details does not post a refund or change stock.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-return-origin.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/static/src/cashier/cashier_action.js

4bc45353d | emadco88 | 2026-12-05 | ab_sales_cashier/ FIX native_header_id issue and use origin_header_id

- Filtered the native cashier queue to match the detail lookup.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-05-native-return-queue.md
- ab_sales_cashier/models/native_inventory.py
