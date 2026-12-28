Reference commit: `6cf366c4` — emadco88 — 2026-12-28
Subject: feat(ab_transfer): support batch-specific unit conversions throughout transfers

Current changes before commit:

- Use batch units for transfer availability and receipt displays, including when no catalog selling unit is configured. Keep the original physical quantity and transfer valuation rules.

Files changed:

- `ab_transfer/changelog.d/2026-12-28-batch-sales-defaults.md`
- `ab_transfer/models/pending_receipt.py`
- `ab_transfer/models/pending_stock_display.py`
- `ab_transfer/models/receipt_return.py`
- `ab_transfer/models/workflow.py`
