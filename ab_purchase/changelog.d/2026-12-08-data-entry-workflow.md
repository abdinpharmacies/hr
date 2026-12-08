9d267f6b | emadco88 | 2026-12-06 | ab_purchase: clarify external references on purchases, notices, and supplier claims

Current changes before commit:

- Data Entry can edit draft invoices and notices, submit them, and send pending-main purchase stock to the store.
- Direct stock writes and journal creation are not granted by Data Entry. Drafts use the existing linked journal header; assign Accounting groups separately when staff need to create one.
- Keep invoice, pending stock, and linked-journal validation in the approved workflows.

Live verification on Central (`erp19`): targeted upgrades passed. An existing Data Entry user could validate the draft invoice and see Submit and To Store, with no direct stock or accounting writes. Replica stock status and receipt lookups passed for serials 75 and 78. Invoice `0000` (ID `354202`) was not submitted; no transaction was posted.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-08-data-entry-workflow.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/models_accounting/ab_purchase__header_inherit.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/security/record_rules_purchase_notice_header.xml
- ab_purchase/views/ab_inventory_header_inherit.xml
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_notice_header.xml
- ab_purchase/views/menus.xml
