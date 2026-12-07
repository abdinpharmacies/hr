## Current changes before commit:

- Create and dispatch transfers from scoped store and batch selections.
- Add the Pending Stock menu and POS badge for purchase and transfer receipts.
- Reserve outgoing pieces immediately. Support full receipt, discrepancy
  reports, cancellation before receipt, and sender return confirmation.
- Retain queued confirmations for retry with the same request identity.
- Add Arabic translations for both supported language codes.

Files changed:

- `ab_transfer/{README.md,__init__.py,__manifest__.py}`
- `ab_transfer/models/{__init__.py,document.py,inventory.py,workflow.py}`
- `ab_transfer/security/{security_groups.xml,record_rules.xml,ir.model.access.csv}`
- `ab_transfer/views/transfer.xml`
- `ab_transfer/static/src/{pending_stock.js,pending_stock.xml}`
- `ab_transfer/i18n/{ar.po,ar_001.po}`
- `ab_transfer/changelog.d/2026-12-07-pending-stock.md`
