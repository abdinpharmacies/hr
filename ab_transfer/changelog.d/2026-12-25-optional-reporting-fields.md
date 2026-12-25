## Recent relevant commit

- Commit: `e44ed70a`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_transfer: include shared store IDs in transfer status
- Include sender and destination store IDs when Branch reads transfer status.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/changelog.d/2026-12-25-shared-store-ids.md

## Current changes before commit:

- Add optional transfer delivery employee, request reference, line batch relation, and line metadata fields for reporting.
- Add the HR dependency for the delivery employee relation, without changing transfer workflows.
- Include the module markers required by the Odoo importer on new Arabic translation entries.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/models/document.py
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/changelog.d/2026-12-25-optional-reporting-fields.md
