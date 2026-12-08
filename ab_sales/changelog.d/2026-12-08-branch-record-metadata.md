8c4317a1 | demo-erp19 | 2026-12-08 | ab_purchase/ ab_sales/ UPD add reject purchase to make it pending_main again

Current changes before commit:

- Preserve historical invoice and line IDs as `res_id` and record the authenticated Branch database serial.
- Retain unmapped invoice and line fields and add an administrator action to remap safe matching fields.

Files changed:

- ab_sales/README.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-branch-record-metadata.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/received_documents.py
- ab_sales/models/receiver.py
- ab_sales/models/sales_metadata.py
- ab_sales/upgrades/19.0.5.0.10/pre-branch-record-id.py
- ab_sales/views/sales_receiver.xml

Live verification (`erp19`): the upgrade retained 34 invoices and 36 invoice
lines. Branch 78 sale `217104` became Central invoice `37`, with Branch line
`542561` linked as Central line `39`. Sale receipt `80` and payment receipt `81`
each appeared once. The sole stock movement (`75`) reduced batch `2820280`,
product `C`, store `1`, from 500 to 499 pieces on both servers. The bound remap
action retained unmatched live metadata and denied a non-admin user.
