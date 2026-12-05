Current changes before commit:

- Use the return’s same-store Odoo sale for contract repricing.
- Keep E-Plus invoice serials separate from local sale identity.

Files changed:

- ab_sales_contract/changelog.d/2026-12-05-return-origin.md
- ab_sales_contract/models/ab_sales_return_header_inherit.py

33a7b49a7 | emadco88 | 2026-10-22 | ab_sales_contract/ UPD add the allowed fields via hook

- Updated the allowed POS fields for contract sales.

Files changed:

- ab_sales_contract/changelog.d/2026-10-22-pos-field-allowlists.md
- ab_sales_contract/models/ab_sales_pos_api_contract.py
