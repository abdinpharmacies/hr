bd286f6995b43c22d9198194dda9f060bffe3507 | Hossam Elsheikh | 2026-12-22 | ab_sales_cashier/Added collect_to_ids as a self-referencing Many2many field on ab_sales_cashier_account

- Add a field to store transfer destinations for cashier accounts.

Files changed:
- `models/journal.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-22-collect-to-field.md`

Current changes before commit:

- Add an editable Transfer Destinations column to Central Cashier Accounts for Cash and Wallet rows. The selector lists existing active Treasury accounts.

Files changed:
- `views/wallet_handover.xml`
- `changelog.d/2026-12-22-handover-transfer-destinations.md`

Validation:
- Upgraded the module in an isolated Odoo 19 Central database. Saved two Treasury destinations in Chrome and verified the Arabic column and existing Linked Account column.
