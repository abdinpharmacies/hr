Current changes before commit:

- Rename the root menu to Sales. Keep Branch Invoices and Branch Returns directly under it.
- Add Customers, Product Cards, Products, Stores, Replica Databases, and Promotion Programs under Sales → Configuration using the existing master views and permissions.
- Translate the navigation labels for Arabic users.

Files changed:
- ab_sales/README.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-05-sales-configuration.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/views/ab_sales_configuration.xml
- ab_sales/views/sales_receiver.xml

Recent commit: c993bf1da | emadco88 | 2026-12-05 | ab_sales/ Restrict received invoices and returns by assigned store
