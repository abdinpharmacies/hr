## 2ca65e860 — demo-erp19 — 2026-12-26

ab_transfer: expose transfer history to Sales Managers

- Expose transfer history to existing Sales Managers.

## Current changes before commit:

- Keep the dispatch revision on receipts, reversals and printouts. Refuse a dispatch if its stores disagree on the effective revision.

Files changed: `models/printing.py`, `models/workflow.py`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.
