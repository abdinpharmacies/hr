5a2c433f | demo-erp19 | 2026-12-08 | ab_purchase UPD enable Data Entry to submit and release purchase stock

- Data Entry can submit and release purchase stock.

Current changes before commit:

- Show the receipt history in Pending Inventory, including submission, release and receipt line actions.
- Apply store access through the linked purchase, including receipts with an empty inventory-header store. Protect rejected receipt lines from posting.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-08-pos-purchase-rejection.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/views/ab_inventory_header_inherit.xml
