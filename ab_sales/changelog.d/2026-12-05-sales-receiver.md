Current changes before commit:
- Replace the passive mirror with a read-only Central sales receiver, enabled per replica.
- Receive invoices and returns with their original lines; reflect branch payment, refund, and cancellation status without posting cash or inventory.
- Deduplicate by authenticated branch event and acknowledge only after the document and journal are saved together.
- Limit reader access to assigned stores and allowed companies, including after store reassignment.

Files changed:
- README.md
- __manifest__.py
- changelog.d/2026-12-05-sales-receiver.md
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/ab_sales_mirror_models.py (removed)
- models/received_documents.py
- models/receiver.py
- security/groups_sales.xml
- security/ir.model.access.csv
- security/rules_sales.xml
- views/sales_mirror_extra_views.xml (removed)
- views/sales_mirror_views.xml (removed)
- views/sales_receiver.xml

Recent commit: 23b8928c8 | emadco88 | 2026-12-05 | ab_sales/ UPD Replace POS workflows with passive sales mirrors, restrict writes by store, and remove ab_product_metadata
