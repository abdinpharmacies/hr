3ce2ffa7 | demo-erp19 | 2026-12-08 | ab_sales/ UPD inherit stock and cashier API roles for Settings administrators

Current changes before commit:

- Add the Central Doctor master and its list, form, and search views without adding Branch prescription products.
- Put Doctors, Employee Access, and POS Roles under Sales → Configuration. Reuse existing employee access and role views and permissions.
- Keep Central Doctors read-only until Branch doctor IDs can be reconciled; the existing replication matches by numeric ID.
- Add the eight Branch POS role permissions to the Central role form and carry over their values for the four matching roles.

Files changed:

- ab_sales/README.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-central-doctor-configuration.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/doctor.py
- ab_sales/models/employee_sales_role.py
- ab_sales/security/ir.model.access.csv
- ab_sales/views/ab_doctor_views.xml
- ab_sales/views/ab_sales_configuration.xml
- ab_sales/views/employee_sales_role.xml

Live verification: Central upgraded `ab_sales` only. All three entries are in
Sales → Configuration. The enrolled Branch replication credential can read the
new empty Doctor table. No doctor, employee access, or role records were
created or imported; Branch still had 590 doctors after the upgrade.

The subsequent POS Roles upgrade verified the eight fields on the Central
form and preserved the Branch values for Sales Manager, Salesperson, Cashier,
and POS Manager. Branch read them through the normal replication connector;
no replication job was triggered or enabled, and no role was created.
