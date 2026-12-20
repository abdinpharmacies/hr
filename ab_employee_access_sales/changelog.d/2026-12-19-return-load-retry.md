# Retry return loading after employee login

Recent module commit: f825ce28 | Alhassan Hossny | 2026-12-15 | ab_employee_access_sales/fix: allow scoped POS stores before Branch verification

Current changes before commit:

- Keep an authorized employee session when return data fails to load and show the error outside the PIN panel.
- Let the employee retry loading without entering the PIN again.
- Translate the Retry action in both Arabic catalogs.

Files changed:

- `ab_employee_access_sales/static/src/sales_return/ab_employee_access_sales_return_patch.js`
- `ab_employee_access_sales/static/src/sales_return/ab_employee_access_sales_return_templates.xml`
- `ab_employee_access_sales/i18n/ar.po`
- `ab_employee_access_sales/i18n/ar_001.po`
- `ab_employee_access_sales/changelog.d/2026-12-19-return-load-retry.md`
