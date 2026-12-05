Current changes before commit:

- Keep contract masters and imported sales amounts; remove checkout and return repricing from mirrored records.

Files changed:
- ab_sales_contract/__manifest__.py
- ab_sales_contract/changelog.d/2026-12-05-passive-erp.md
- ab_sales_contract/models/__init__.py
- ab_sales_contract/models/ab_sales_header_inherit.py
- ab_sales_contract/models/ab_sales_header_total_invoice_discount.py
- ab_sales_contract/models/ab_sales_line_inherit.py
- ab_sales_contract/models/ab_sales_pos_api_contract.py
- ab_sales_contract/models/ab_sales_return_header_inherit.py
- ab_sales_contract/models/ab_sales_ui_api_contract.py
- ab_sales_contract/security/ir.model.access.csv
- ab_sales_contract/static/src/pos/pos_action_contract.scss
- ab_sales_contract/static/src/pos/pos_action_contract_inherit.xml
- ab_sales_contract/static/src/pos/pos_action_contract_patch.js
- ab_sales_contract/tests/__init__.py
- ab_sales_contract/tests/test_ab_sales_contract_store_restriction.py
- ab_sales_contract/tests/test_ab_sales_return_contract.py

Recent commit: 5a9f3105a | Hossam Elsheikh | 2026-12-01 | ab_sales_contract: Enforce one product-card rule per contract
