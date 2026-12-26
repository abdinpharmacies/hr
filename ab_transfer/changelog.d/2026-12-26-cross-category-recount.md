## 2417ec15f — emadco88 — 2026-12-26

Version batch recount corrections on Central

- Record the transfer batch revision and verify that both stores applied it.

Files changed: `models/printing.py`, `models/workflow.py`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.

## Current changes before commit:

- Print and validate corrected package quantities and amounts without using the original sales conversion for stock.
- Display corrected package quantities for reservation releases.
- Keep supplier returns on the original purchase workflow when a batch has changed category.

Files changed: `models/printing.py`, `models/reservation.py`, `models/workflow.py`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-cross-category-recount.md`.
