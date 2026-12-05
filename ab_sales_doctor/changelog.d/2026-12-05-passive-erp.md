Current changes before commit:

- Keep the doctor directory and reporting fields without POS submission or prescription-generation callbacks.

Files changed:
- ab_sales_doctor/__manifest__.py
- ab_sales_doctor/changelog.d/2026-12-05-passive-erp.md
- ab_sales_doctor/models/__init__.py
- ab_sales_doctor/models/ab_sales_header.py
- ab_sales_doctor/models/ab_sales_line.py
- ab_sales_doctor/models/ab_sales_pos_api.py
- ab_sales_doctor/models/ab_sales_ui_api.py
- ab_sales_doctor/static/src/pos/bill_wizard_doctor_filter.js
- ab_sales_doctor/static/src/pos/bill_wizard_doctor_filter.scss
- ab_sales_doctor/static/src/pos/bill_wizard_doctor_filter.xml
- ab_sales_doctor/static/src/pos/pos_action_doctor.js
- ab_sales_doctor/static/src/pos/pos_action_doctor.scss
- ab_sales_doctor/static/src/pos/pos_action_doctor.xml
- ab_sales_doctor/tests/__init__.py
- ab_sales_doctor/tests/test_doctor_prescription.py

Recent commit: 0687472d3 | emadco88 | 2026-11-11 | NEW INIT from dev-central19
