6cacb5e238393a4b7fe9defac54eb812e448212d | Hossam Elsheikh | 2026-12-22 | ab_sales_cashier/Added collect_to_ids as a self-referencing Many2many field on ab_sales_cashier_account

- Add a field to store transfer destinations for cashier accounts.

Files changed:
- `models/journal.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-22-collect-to-field.md`

Current changes before commit:

- Read the Branch account’s configured Treasury destinations from `collect_to_ids`. An empty field allows every eligible Treasury account for the store.
- Show the first transfer row when Drawer Handover opens, select a sole destination automatically, and check the configured destinations again at confirmation.

Files changed:
- `models/journal_workflow.py`
- `static/src/cashier/drawer_dialog.js`
- `static/src/cashier/drawer_dialog.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-22-handover-transfer-destinations.md`

Validation:
- Upgraded the module in an isolated Odoo 19 Branch database. Verified destination filtering from the local account field and cashier authorization.
- Confirmed optional transfers, invalid destination rejection, and retrieval of an already-posted handover after configuration changed. Checked destination selection, stale drafts, and Arabic messages in Chrome.
