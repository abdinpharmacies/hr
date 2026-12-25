## Recent relevant commit

- Commit: `458f5a1d`
- Author: emadco88
- Date: 2026-12-24
- Original subject: ab_transfer: support fractional POS quantities and submit validation
- Validate fractional quantities in the POS transfer and pending receipt workflows.

Files changed:

- ab_transfer/models/pending_receipt.py
- ab_transfer/static/src/transfer_batch_tools.js
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml

## Current changes before commit:

- Match incoming transfer sender and destination by shared store ID.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/changelog.d/2026-12-25-shared-store-ids.md
