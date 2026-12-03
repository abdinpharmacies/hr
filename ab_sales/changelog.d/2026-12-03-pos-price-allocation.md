363d98b8 | hossam elsheikh | 2026-12-01 | ab_sales: Open saved-bill returns through employee login and update UoM fixtures

- Opened saved-bill returns through employee login and updated unit fixtures.

Files changed:

- ab_sales/changelog.d/2026-12-01-bill-wizard-return.md
- ab_sales/changelog.d/2026-12-01-unified-units.md
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py
- ab_sales/tests/__init__.py

Current changes before commit:

- Show each eligible price for priced products and pool all eligible quantities at one price for unpriced products.
- Show availability in the selling unit after earlier lines, preserve the selected price and return the cashier to the draft for a changed balance or price.
- Check the shortfall reason on each affected line, including details for Other.

Files changed:

- ab_sales/changelog.d/2026-12-03-pos-price-allocation.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_product_inherit.py
- ab_sales/models/ab_sales_line.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/zz_pos_unavailable_reason.xml
- ab_sales/static/src/pos/zz_pos_unavailable_reason_patch.js
- ab_sales/tests/test_pos_price_badges.py
