## 2bca52cd — emadco88 — 2026-12-27

ab_inventory_management/batch correction implementation

- Apply selling price and unit corrections from the Branch request window.

Files changed: `__manifest__.py`, `changelog.d/2026-12-27-correction-submission.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/__init__.py`, `models/holds.py`, `models/recount.py`, `models/stock.py`, `models/submission.py`, `static/src/correction_requests.js`, `static/src/correction_requests.xml`.

## Current changes before commit:

- Ignore empty legacy recount outboxes and retry outstanding correction confirmations without reposting inventory.
- Validate package conversions, report confirmation errors in chatter and refresh holds after successful delivery.

Files changed: `i18n/ar.po`, `i18n/ar_001.po`, `models/recount.py`, `models/stock.py`, `models/submission.py`, `changelog.d/2026-12-28-batch-packaging.md`.
