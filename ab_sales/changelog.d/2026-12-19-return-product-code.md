Current changes before commit:

- Display the product's current code on returns instead of its legacy E-Plus item ID.
- Remove the legacy ID from return screens while retaining it for the E-Plus connector.

Files changed:

- ab_sales/changelog.d/2026-12-19-return-product-code.md
- ab_sales/models/ab_sales_return_line.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/views/ab_sales_return.xml
- ab_sales/views/ab_sales_return_line.xml
