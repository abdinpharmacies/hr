## dca639769 — emadco88 — 2026-12-26

Fix Odoo module marker for recount translation

- Restore the module marker needed for Arabic recount translations.

Files changed: `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.

## Current changes before commit:

- Show the corrected unit category in the recount workspace and validate its synchronized record and original sales package.
- Keep the same acknowledgement and retry workflow when receiving a cross-category recount.
- Resolve the original sale by its stored line ID when posting sales and returns.

Files changed: `models/recount.py`, `static/src/batch_holds.xml`, `i18n/ar.po`,
`i18n/ar_001.po`, `changelog.d/2026-12-26-cross-category-recount.md`.
