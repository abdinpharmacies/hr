## fae58c75 — emadco88 — 2026-12-26

Support cross-category batch recounts on Branch

- Validate cross-category batch revisions while preserving the original sales unit and historical valuation.

Files changed: `models/recount.py`, `static/src/batch_holds.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-cross-category-recount.md`.

## Current changes before commit:

- Open Correction Requests next to Transfer POS and let authorized receivers apply price and unit corrections.
- Apply selling-price changes only to the selected batch and post any approved unit adjustment once.
- Show application activity, retry Central acknowledgement, and consume corrections linked to original receipts.

- Apply and display batch-only corrections using the approved batch revision.

Files changed: `__manifest__.py`, `models/__init__.py`, `models/holds.py`, `models/recount.py`, `models/stock.py`, `models/submission.py`, `static/src/correction_requests.js`, `static/src/correction_requests.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-27-correction-submission.md`.
