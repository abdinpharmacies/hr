85ef0520 | hager yasser | 2026-12-21 | ab_transfer/FEAT: add transfer slip reports and print snapshots

- Add the branch transfer slip and preserve a print snapshot for transfer history.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-21-transfer-slip-printing.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/printing.py
- ab_transfer/models/workflow.py
- ab_transfer/report/transfer_slip.xml

Current changes before commit:

- Show a Pending by Batch badge beside the document reference in the Pending Inventory list. Distinguish pending balances, empty balances, and balances that need review using the same stock projection as the document.
- Fetch statuses in one read-only request for visible inventory headers. Refresh after a batch stock action and show when a status could not be loaded.
- Flag older batches with invalid unit conversions for review and show the document's empty message only after a successful balance read.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-23-pending-inventory-badges.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/pending_reservation.py
- ab_transfer/static/src/pending_inventory_list.js
- ab_transfer/static/src/pending_inventory_list.xml
- ab_transfer/static/src/reservation_balances.js
- ab_transfer/static/src/reservation_balances.xml
- ab_transfer/views/transfer.xml

Verification:

- Compared the list statuses with the document projection for 93 live headers, including signed movements and transfer headers. Tested offsetting movement and review cases in memory.
- Verified denied access for a user without inventory-header read access, refresh after a batch action, paging, and stale-response handling.
- Checked both Arabic catalogs with msgfmt, tested their runtime labels, and verified Odoo could bundle the new assets.
