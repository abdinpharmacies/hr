364e19bc64c139f5873dee12061e98b95a1bc7eb | Hossam Elsheikh | 2026-12-03 | ab_central_sync/refactor priced products

Current changes before commit:

- Resolve Arabic catalog merge markers, retaining both Inventory and Model API translations and merging current POT references.
- Resolve access CSV merge markers without changing any access-rule values.
- Document the approved local legacy-unit conversion, verified backup, targeted upgrades and unchanged inventory, pricing and accounting evidence.
- Record successful recovery of the original Model API request without JSON recovery files or duplicate creation.

Files changed:

- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/security/ir.model.access.csv
- ab_central_sync/API_SETUP.md
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-03-central-unit-upgrade-repair.md
