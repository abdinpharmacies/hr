Current changes before commit:

- Replicate read-only store wallets after store synchronization. An explicit, reconciled cutover maps historical native settlements without re-collecting them.
- Allocate sales and refunds across permitted wallets, with a signed-in employee, one document settlement and immutable allocation identities. Keep legacy closing out of enabled drawers.
- Declare wallets blindly through the Central handover API, transfer cash for a stated purpose, recover lost confirmations and carry only the declared remainder.
- Validated on an isolated branch and Central over real HTTP: scoped wallet download, historical cutover, split collection, receiver catch-up, blind preview, purpose transfer, retry and next-period opening. Tested refund restrictions, raw ledger denial, OWL dialogs in headless Chrome, targeted upgrade and Arabic UI.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-wallet-handover.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/models/split_payment.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/views/wallet_handover.xml

affd719e7 | emadco88 | 2026-12-05 | ab_sales_cashier/ FIX use session.employee_id instead of user_id

- Use the PIN session employee when recording native drawer counts.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-close-session-employee.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/ab_sales_cashier_close_wizard.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/views/cashier_close_wizard.xml
