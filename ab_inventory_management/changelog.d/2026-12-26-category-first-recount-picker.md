## 2417ec15f — emadco88 — 2026-12-26

Version batch recount corrections on Central

- Track versioned stock-unit recounts and Branch acknowledgement without replacing the batch.

Files changed: `models/__init__.py`, `models/correction.py`, `models/quarantine.py`,
`models/recount.py`, `models/release.py`, `models/stock.py`, `views/correction.xml`,
`i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-recount.md`.

## Current changes before commit:

- Start the recount picker from the UoM category and automatically select its sole eligible unit.
- Limit the unit picker to active units in the selected category and show the selected factor.
- Allow a different category to be planned in the draft while keeping cross-category publication blocked.

Files changed: `models/recount.py`, `views/correction.xml`, `i18n/ar.po`, `i18n/ar_001.po`,
`changelog.d/2026-12-26-category-first-recount-picker.md`.
