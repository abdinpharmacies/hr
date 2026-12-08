## Current changes before commit:

- Match the replica Transfer POS layout with a slim draft rail, store
  pickers, local product cards, a transfer lines grid, and a solid backdrop.
- Use one Pending Stock badge for incoming purchases and transfers without
  changing either approval workflow or counting outgoing reservations.
- Search for available batches in the local Branch ledger before dispatch.
- Group receipt counts by product and validate the exact totals online before
  posting the original batch movements.
- Keep transfer form fields responsive without mixed-unit Sass calculations
  that prevent Odoo from loading the stylesheet.

Files changed:

- `ab_transfer/__manifest__.py`
- `ab_transfer/README.md`
- `ab_transfer/i18n/{ar.po,ar_001.po}`
- `ab_transfer/models/{__init__.py,pending_receipt.py,workflow.py}`
- `ab_transfer/static/src/{pending_stock.js,pending_stock.xml,transfer_window.js,transfer_window.scss,transfer_window.xml}`
- `ab_transfer/views/transfer.xml`
- `ab_transfer/changelog.d/2026-12-08-transfer-pos-window.md`
