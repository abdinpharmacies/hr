## e66828f4 — demo-erp19 — 2026-12-26

Support cross-category batch recounts on Central

- Allow recounting a batch in a different unit category while preserving its original sales unit and transaction history.

Files changed: `models/recount.py`, `views/correction.xml`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-cross-category-recount.md`.

## Current changes before commit:

- Let inventory managers remove and re-add a selected store while the correction is a draft.
- Keep active corrections and their store history locked and retain the check for affected stores before requesting a hold.

Files changed: `models/correction.py`, `views/correction.xml`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-draft-store-removal.md`.
