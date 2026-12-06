Current changes before commit:

- Clarify external system references in the addon’s user-facing terminology. Includes Arabic translations.

Files changed:
- ab_hr/changelog.d
- ab_hr/i18n/ar.po
- ab_hr/i18n/ar_001.po
- ab_hr/models/ab_hr_employee.py

c9dace569 | Hossam Elsheikh | 2026-12-01 | ab_hr: Remove duplicate employee access rules

- ab_hr: Remove duplicate employee access rules.

Files changed:
- ab_hr/changelog.d
- ab_hr/security/ir.model.access.csv

# HR changes

## fc442c47 | Hossam Elsheikh | 2026-11-22 | ab_hr: refresh employee department after transfers

- Refresh the employee’s stored department and job when the occupied assignment changes. The selected primary job continues to determine the profile when an employee holds multiple jobs.

- Restrict employee ID and birth-date exports for users whose sole HR role is Basic Data, including related cost-center columns and grouped Excel labels. Higher HR roles retain access with the standard Odoo export permission.

Files changed:

- ab_hr/__init__.py
- ab_hr/__manifest__.py
- ab_hr/changelog.d
- ab_hr/controllers/__init__.py
- ab_hr/controllers/export.py
- ab_hr/i18n/ar.po
- ab_hr/i18n/ar_001.po
- ab_hr/models/__init__.py
- ab_hr/models/ab_hr_employee.py
- ab_hr/models/costcenter.py

## Recent commit

- Commit: `52396002594a49a2d9aaff151e333ba02f896734`
- Author: Hossam Elsheikh
- Date: 2026-11-17T15:16:31+02:00
- Original commit subject: ab_hr/FIX: repair employee forms, history dates and manpower searches
- Repaired employee forms, history dates and manpower searches, and restored the original access rules and job-action authorization.

Files changed:

- `ab_hr/changelog.d`
- `ab_hr/i18n/ar.po`
- `ab_hr/i18n/ar_001.po`
- `ab_hr/models/ab_hr_employee.py`
- `ab_hr/models/history.py`
- `ab_hr/models/job_wizard.py`
- `ab_hr/models/manpower.py`
- `ab_hr/models/report_wizard.py`
- `ab_hr/views/ab_hr_employee.xml`
- `ab_hr/views/history.xml`

Current changes before commit:

- Remove two redundant ACL rows that caused a duplicate XML identifier error during module installation. Retain the existing read permissions for personnel specialists, payroll specialists and HR basic data users.

Files changed:

- ab_hr/security/ir.model.access.csv
- ab_hr/changelog.d
