Current changes before commit:

- Keep handover drafts in the browser, scoped to the database, Odoo user, PIN employee and store, without creating a draft journal entry from the cashier window.
- Restore counts and transfers only for the same handover reference and cutoff. If the drawer moved on after an uncertain confirmation, look up the original receipt under the current PIN session instead of submitting it again.
- Derive drawer ownership, the next journal serial, and the active shift from posted journal entries under the existing store lock. Only accounts, journal entries, and journal lines are permanent cashier models.
- Retire the replaced models, their views and security records, and use a Settings-only client action to post verified openings directly to the journal.
- Preserve PIN access and the current sale-payment, return-refund, and handover workflows. Do not reset the retained journal as part of a code upgrade.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-10-handover-browser-draft.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/ab_sales_cashier_close_wizard.py (removed)
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/models/split_payment.py (removed)
- ab_sales_cashier/models/wallet.py (removed)
- ab_sales_cashier/models/wallet_replication.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/handover_draft_cache.js
- ab_sales_cashier/static/src/cashier/journal_opening.js
- ab_sales_cashier/static/src/cashier/journal_opening.xml
- ab_sales_cashier/views/cashier_close_wizard.xml (removed)
- ab_sales_cashier/views/journal.xml
- ab_sales_cashier/views/native_inventory.xml (removed)

Branch deployment: `ab_branch_api` 19.0.5.8.0, `ab_sales_cashier` 19.0.6.0.0 and `ab_sales_queue` 19.0.1.0.5 on `abdin_replica19`. Both services recovered after restart. Nine empty retired tables were removed; the three account definitions remained intact, and Callcenter writes stayed disabled. The English and Arabic opening actions and a real internal-only cashier PIN session passed read-only checks. Browser draft and receipt recovery previously passed using existing handover input.

Delivery preflight: Central still has the ten entries numbered 23–32 for replica 78, store `1`, and the previous shift 2 close is waiting for journal entries. The Branch journal is empty after the operator's earlier reinstall. No new cashier transaction was posted and no Central data was changed; don't start a new journal sequence against the old mirror.

1a3d8fc5 | emadco88 | 2026-12-10 | Allow PIN-authorized internal users to close cashier drawers

- Enabled drawer handover for internal users with a store-authorized employee Cashier PIN session.
- Kept the existing drawer ownership and store checks, and hid the control before PIN authentication.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-10-pin-cashier-handover.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/static/src/cashier/cashier_action.xml
