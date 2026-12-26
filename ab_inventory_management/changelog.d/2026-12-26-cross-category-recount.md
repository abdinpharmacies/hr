## cbdb7ee7d — emadco88 — 2026-12-26

Use a category-first picker for Central batch recounts

- Start a recount draft with a unit category and select its sole active unit automatically.

Files changed: `models/recount.py`, `views/correction.xml`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-category-first-recount-picker.md`.

## Current changes before commit:

- Allow a different stock unit category when one corrected package corresponds to one original default sales package.
- Preserve the catalog unit, prices and historical conversion; require Branch support before staging or receiving the recount.
- Require review instead of posting a stock notice with the old purchase conversion.

Files changed: `models/recount.py`, `views/correction.xml`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-cross-category-recount.md`.
