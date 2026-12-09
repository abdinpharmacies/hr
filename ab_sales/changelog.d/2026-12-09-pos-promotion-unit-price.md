f0791b2e | emadco88 | 2026-12-07 | ab_sales/ FIX for independent ab_sales_inventory

Current changes before commit:

- Restore the shared unit-price conversion so an eligible POS promotion can calculate its discount instead of raising a server error.
- Use the selected unit price for both the promotion and return calculations. Keep the stock shortage checks unchanged.

Files changed:

- ab_sales/models/ab_sales_header.py
- ab_sales/STOCK_LEDGER.md
- ab_sales/changelog.d/2026-12-09-pos-promotion-unit-price.md

Branch verification: store `1` (ID `27`), product `113391`, and promotion `majestic` (ID `2174`). One box at 450 had no discount; two boxes previewed a discount of 225 and a total of 675, including when split across lines. Available stock stayed at 1 box. Alternate unit conversion matched for promotion and contract returns; public access was denied. No sale or stock movement was created.
