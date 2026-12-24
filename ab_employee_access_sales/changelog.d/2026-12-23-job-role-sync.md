### Source commits (`dev-stock19`)

- `78a92ce8f` — hager yasser — 2026-10-07 — ab_employee_access_sales/FEAT(#20674): Automatic Employee Sales Role Assignment
  - Added job-to-sales-role configuration and scheduled employee access synchronization.
- `827c304d4` — emadco88 — 2026-10-08 — ab_employee_access_sales/FIX(#20674): Sync employee login eligibility and single-store access
  - Updated login eligibility and single-store assignments without replacing existing roles, PINs, or custom permissions.

### Current changes before commit:

- Ported job-to-sales-role mapping and the four-hour sync to `dev-migrate19`, with the job inactive on install.
- Put the mapping beside the existing POS Roles menu and limited access to Settings administrators.
- Added Arabic translations without bringing over the legacy POS, cashier, and session integrations.

Files changed:

- `ab_employee_access_sales/__init__.py`
- `ab_employee_access_sales/__manifest__.py`
- `ab_employee_access_sales/models/__init__.py`
- `ab_employee_access_sales/models/ab_employee_access.py`
- `ab_employee_access_sales/models/ab_employee_access_sales_job_role_mapping.py`
- `ab_employee_access_sales/security/ir.model.access.csv`
- `ab_employee_access_sales/views/ab_employee_access_sales_job_role_mapping_views.xml`
- `ab_employee_access_sales/views/menus.xml`
- `ab_employee_access_sales/data/employee_sales_access_cron.xml`
- `ab_employee_access_sales/i18n/ar.po`
- `ab_employee_access_sales/i18n/ar_001.po`
- `ab_employee_access_sales/changelog.d/2026-12-23-job-role-sync.md`
