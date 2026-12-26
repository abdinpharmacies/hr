## 6edf16a26 — emadco88 — 2026-12-26

Receive versioned batch recount corrections at Branch

- Dispatch, receive, and print transfers using their recorded batch revision.

Files changed: `models/pending_stock_display.py`, `models/printing.py`,
`models/workflow.py`, `i18n/ar.po`, `i18n/ar_001.po`,
`changelog.d/2026-12-26-batch-recount.md`.

## Current changes before commit:

- Pick, dispatch and print the corrected stock package and verify the receiving store has the same revision.
- Prevent using recount quantities against old supplier receipts; leave supplier return review on the original purchase.

Files changed: `models/pending_receipt.py`, `models/pending_stock_display.py`,
`models/printing.py`, `models/receipt_return.py`, `models/workflow.py`,
`static/src/transfer_window.js`, `i18n/ar.po`, `i18n/ar_001.po`,
`changelog.d/2026-12-26-cross-category-recount.md`.
