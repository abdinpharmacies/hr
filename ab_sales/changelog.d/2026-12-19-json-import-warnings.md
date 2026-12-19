Current changes before commit:

- Keep import warnings on the existing Central Branch invoice field even if the historical importer is removed.
- Preserve the existing warning data and prevent metadata remapping from replacing it.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-19-json-import-warnings.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/received_documents.py
