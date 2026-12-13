05fd6f34 | demo-erp19 | 2026-12-10 | Receive Branch sales, stock, and cashier records independently

Current changes before commit:

- Accept authenticated customer registration from the Branch POS and create the customer in Central Odoo.
- Reuse the existing active customer on repeat requests and flag ambiguous or archived phone matches for review.

Files changed:

- ab_sales/changelog.d/2026-12-13-pos-customer-registration.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/customer_registration.py
