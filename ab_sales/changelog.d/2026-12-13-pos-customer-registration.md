f0791b2e | emadco88 | 2026-12-07 | ab_sales/ FIX for independent ab_sales_inventory

Current changes before commit:

- Register customers from the Branch POS Add popup through Central Odoo using the employee's signed-in store.
- Trigger the existing customer replication job when it is available and use the matching Branch customer after it arrives.
- Keep customer details on the draft and submitted invoice when Central cannot confirm registration or replication is pending.

Files changed:

- ab_sales/changelog.d/2026-12-13-pos-customer-registration.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/ab_sales_pos_customer.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
