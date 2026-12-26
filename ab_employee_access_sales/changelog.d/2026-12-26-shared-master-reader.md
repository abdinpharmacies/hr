## Recent relevant commit

- Commit: `4e594fbc`
- Author: demo-erp19
- Date: 2026-12-24
- Original subject: ab_employee_access_sales: Add HR job role mapping and sync
- Map sales roles from HR jobs and synchronize employee access through the existing workflow.

Files changed: `__init__.py`, `__manifest__.py`, `changelog.d/2026-12-23-job-role-sync.md`, `data/employee_sales_access_cron.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `models/__init__.py`, `models/ab_employee_access.py`, `models/ab_employee_access_sales_job_role_mapping.py`, `security/ir.model.access.csv`, `views/ab_employee_access_sales_job_role_mapping_views.xml`, `views/menus.xml`.

## Current changes before commit:

- Allow Shared Master Models Readers to replicate HR job-to-sales-role mappings without changing those mappings.

Files changed: `changelog.d/2026-12-26-shared-master-reader.md`, `security/ir.model.access.csv`.
