f6555a5e8 | emadco88 | 2026-12-05 | ab_sales/ UPD move ab_branch_sync capabilities to ab_sales/

Current changes before commit:
- Review posted branch shortage lines locally and choose live Central batches for partial issues. Save the reviewed selection before posting and recover an uncertain result by the same ID.
- Credit each shortage reservation only in snapshots containing the corresponding posted Central movement. Send bill reports only when Central advertises its sales receiver.

Files changed:
- ab_sales/models/local_shortage.py
- ab_sales/models/__init__.py
- ab_sales/models/purchase_receipt.py
- ab_sales/models/offline_sales.py
- ab_sales/models/offline_inventory.py
- ab_sales/static/src/pos/shortage_dialog.js
- ab_sales/static/src/pos/shortage_dialog.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-05-local-shortage-report.md
