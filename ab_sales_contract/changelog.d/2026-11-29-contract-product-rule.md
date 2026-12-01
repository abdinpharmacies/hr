# ab_sales_contract

0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Added the sales contract rules and store restrictions on migrate.

Files changed:

- ab_sales_contract/.i18n_before_bill_info/ar.po
- ab_sales_contract/.i18n_before_bill_info/ar_001.po
- ab_sales_contract/__init__.py
- ab_sales_contract/__manifest__.py
- ab_sales_contract/changelog.d/2026-08-30-total-after-discount-list-column.md
- ab_sales_contract/changelog.d/2026-10-12-contract-promotions.md
- ab_sales_contract/changelog.d/2026-10-13-pos-discount-total.md
- ab_sales_contract/changelog.d/2026-10-15-pos-manual-promotions.md
- ab_sales_contract/changelog.d/2026-10-15-promotion-bill-cap.md
- ab_sales_contract/changelog.d/2026-10-15-promotion-customer-context.md
- ab_sales_contract/changelog.d/2026-10-22-pos-field-allowlists.md
- ab_sales_contract/i18n/ar.po
- ab_sales_contract/i18n/ar_001.po
- ab_sales_contract/models/__init__.py
- ab_sales_contract/models/ab_contract.py
- ab_sales_contract/models/ab_contract_product_origin.py
- ab_sales_contract/models/ab_customer_inherit.py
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
- ab_sales_contract/views/ab_customer_inherit.xml
- ab_sales_contract/views/ab_sales_contract_views.xml

Current changes before commit:

- Enforce one discount rule per contract and product card on Odoo 19.

Files changed:

- ab_sales_contract/changelog.d/2026-11-29-contract-product-rule.md
- ab_sales_contract/models/ab_contract_product_origin.py
- ab_sales_contract/i18n/ar.po
- ab_sales_contract/i18n/ar_001.po
