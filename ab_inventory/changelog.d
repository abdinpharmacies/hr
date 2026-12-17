Current changes before commit:

- List pending stock once per inventory header with a single line table and receipt metadata.
- Show the selling price in the largest and smallest units when a verified quote is available.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory_header.py
- ab_inventory/static/src/pending_stock.js
- ab_inventory/static/src/pending_stock.xml
- ab_inventory/static/src/pending_stock_cards.js

20f40244 | emadco88 | 2026-12-17 | ab_inventory: Share Pending Stock across the backend and POS

- Shared Pending Stock across the backend and POS.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/ab_inventory_header.py
- ab_inventory/static/src/pending_stock.js
- ab_inventory/static/src/pending_stock.xml

1a9c004d | emadco88 | 2026-12-16 | ab_inventory/ FIX qty to decimal

- Support fractional stock quantities in inventory movements and reports.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/models/ab_inventory.py
- ab_inventory/report/ab_inventory_balance_report.py
- ab_inventory/report/ab_inventory_period_report.py

Recent commit: 84a79a12a | Hossam Elsheikh | 2026-12-02 | ab_inventory/refactoring

43af8349 | emadco88 | 2026-11-09 | migrate19 INIT

- Added the migrate purchase inventory ledger and historical document references.

Files changed:

- ab_inventory/__init__.py
- ab_inventory/__manifest__.py
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory.py
- ab_inventory/models/ab_inventory_header.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/ab_product_inherit.py
- ab_inventory/models/ab_product_source_inherit.py
- ab_inventory/models/ab_product_source_pending.py
- ab_inventory/security/ir.model.access.csv
- ab_inventory/static/description/icon.png
- ab_inventory/views/ab_inventory_header.xml
- ab_inventory/views/ab_product_source_inherit.xml
- ab_inventory/views/ab_product_source_pending.xml
- ab_inventory/views/menus.xml

d4ad6749 | Hossam Elsheikh | 2026-12-01 | ab_inventory: Expose store-scoped stock movements and balance reports

- Added store-scoped stock reports.

Files changed:

- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory_process.py

# ab_inventory

b3b2d879 | hossam elsheikh | 2026-12-01 | ab_inventory: Use recorded batch conversions for stock movements

- Used recorded batch conversions when posting stock.

Files changed:

- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/ab_product_inherit.py
- ab_inventory/models/ab_product_source_inherit.py
- ab_inventory/models/ab_product_source_pending.py

Current changes before commit:

- Include all saved movements in the live store’s physical balance report.

Files changed:

- ab_inventory/changelog.d
- ab_inventory/models/ab_inventory_process.py

8b8db5b7 | emadco88 | 2026-12-07 | ab_inventory/ UPD from proxmox-3

Current changes before commit:

- Store inventory movement quantities with six decimal places on this deployment.
- Keep existing whole-piece movements and preserve fractional quantities in the balance, period summary, and period movement reports.

Files changed:

- ab_inventory/__manifest__.py
- ab_inventory/models/ab_inventory.py
- ab_inventory/changelog.d
- ab_inventory/report/ab_inventory_balance_report.py
- ab_inventory/report/ab_inventory_period_report.py
