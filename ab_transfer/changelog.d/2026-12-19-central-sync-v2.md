Current changes before commit:

- Route transfer events through the common Central sync dispatcher without changing store or stock checks.
- Preserve transfer header metadata and optional-field warnings.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-19-central-sync-v2.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/document.py
- ab_transfer/models/workflow.py
