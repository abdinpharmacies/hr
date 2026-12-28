## f9f06062 — demo-erp19 — 2026-12-28

ab_inventory_management/udpate price correction and prepare unit correction

- Start corrections by product and select one or several batches for review.

Files changed: `changelog.d/2026-12-28-batch-search.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/submission.py`, `static/src/correction_form.js`, `static/src/correction_form.xml`, `views/correction.xml`.

## Current changes before commit:

- Limit moderators to price corrections and reserve batch unit corrections for managers in single and bulk flows.
- Hide product-wide unit changes from the picker while preserving existing requests.
- Keep empty legacy recount fields out of price submissions so moderators can save prices.
- Select a sales package separately from the counted unit in single and bulk batch corrections. Preview their conversion.
- Retain the package on later price corrections. Check the Branch conversion before completing a staged adjustment.
- Allow a completed store recount to submit without asking for the hidden legacy hold decision.

Files changed: `i18n/ar.po`, `i18n/ar_001.po`, `models/submission.py`, `static/src/correction_form.js`, `static/src/correction_form.xml`, `views/correction.xml`, `changelog.d/2026-12-28-batch-packaging.md`.
