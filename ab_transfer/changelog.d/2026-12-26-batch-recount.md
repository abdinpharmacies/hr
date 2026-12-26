## e614f2035 — emadco88 — 2026-12-26

ab_transfer/ FIX read only from store

- Preserve the selected originating store on read-only transfer screens.

## Current changes before commit:

- Use the corrected revision on new dispatches and preserve the dispatch revision in receipt and slip rendering.

Files changed: `models/pending_stock_display.py`, `models/printing.py`, `models/workflow.py`,
`i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.
