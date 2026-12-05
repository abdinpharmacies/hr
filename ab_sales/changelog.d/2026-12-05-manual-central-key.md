Current changes before commit:

- Save the Central connection API key as entered, including on rotation. Use **Encrypt Parameter Value** before connecting with a new key.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/models/offline_inventory.py
- ab_sales/changelog.d/2026-12-05-manual-central-key.md

8da613096 | emadco88 | 2026-12-05 | ab_sales/ FIX performance by adding ab_sales_line.header_id index and other fixes

- Indexed sale lines by header for faster invoice lookups.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/models/ab_sales_line.py
- ab_sales/changelog.d/2026-12-05-index-sale-lines.md
