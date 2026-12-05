Current changes before commit:

- Keep the optional employee cashier screen bridge dependent on operational native inventory. Installing the Central treasury must not install the Branch POS screen bridge.

Files changed:

- ab_employee_access_sales_cashier/__manifest__.py
- ab_employee_access_sales_cashier/changelog.d

0687472d3 | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Introduce the employee cashier sign-in bridge.

Files changed:

- ab_employee_access_sales_cashier/__init__.py
- ab_employee_access_sales_cashier/__manifest__.py
- ab_employee_access_sales_cashier/changelog.d
- ab_employee_access_sales_cashier/i18n/ar.po
- ab_employee_access_sales_cashier/i18n/ar_001.po
- ab_employee_access_sales_cashier/models/__init__.py
- ab_employee_access_sales_cashier/models/ab_sales_cashier_api.py
- ab_employee_access_sales_cashier/static/src/cashier/cashier.scss
- ab_employee_access_sales_cashier/static/src/cashier/cashier_patch.js
- ab_employee_access_sales_cashier/static/src/cashier/cashier_templates.xml

Current changes before commit:

- Move employee PIN and session enforcement for cashier operations into an optional bridge module.
- Keep employee POS and return access available when the cashier module is not installed.
- Add complete Arabic catalogs for both supported language codes and translate frontend messages.

Files changed:

- ab_employee_access_sales_cashier/__init__.py
- ab_employee_access_sales_cashier/__manifest__.py
- ab_employee_access_sales_cashier/changelog.d
- ab_employee_access_sales_cashier/i18n/ar.po
- ab_employee_access_sales_cashier/i18n/ar_001.po
- ab_employee_access_sales_cashier/models/__init__.py
- ab_employee_access_sales_cashier/models/ab_sales_cashier_api.py
- ab_employee_access_sales_cashier/static/src/cashier/cashier_patch.js
- ab_employee_access_sales_cashier/static/src/cashier/cashier_templates.xml
- ab_employee_access_sales_cashier/static/src/cashier/cashier.scss

Validation:

- Fresh isolated installation of the cashier bridge passed with the native sales stack.
- Both Arabic catalogs pass `msgfmt --check-format` with no untranslated entries.
