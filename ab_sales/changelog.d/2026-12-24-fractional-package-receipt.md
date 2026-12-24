2f2932c0 | emadco88 | 2026-12-24 | Move Central stock revisions off store records

- Moved Central's stock revision tracking to a dedicated record.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-24-store-stock-revision.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/local_stock.py
- ab_sales/models/receiver.py
- ab_sales/models/record_sync.py
- ab_sales/models/stock_revision.py
- ab_sales/security/ir.model.access.csv

Current changes before commit:

- Validate branch purchase receipts against the posted stock count for mixed whole and fractional entries, or the exact historical conversion, without changing invoice quantities or receipt approval.

Files changed:

- ab_sales/changelog.d/2026-12-24-fractional-package-receipt.md
- ab_sales/models/receiver.py
