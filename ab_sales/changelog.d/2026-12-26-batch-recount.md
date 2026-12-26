## 52f1b57ea — emadco88 — 2026-12-25

ab_sales: send approved Branch reporting fields

- Send the explicitly approved sales reporting fields to Central.

## Current changes before commit:

- Price and allocate new sales using the active store revision and use original stock evidence for returns.
- Transmit the revision recorded at posting, not the current revision at retry.

Files changed: `models/ab_sales_return_ui_api.py`, `models/record_sync.py`, `models/stock_ledger.py`,
`i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.
