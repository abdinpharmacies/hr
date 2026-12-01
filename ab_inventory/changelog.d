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

Current changes before commit:

- Load the inventory privilege and operator and manager roles needed by native Sales and Central Synchronization.
- Allow administrators to assign inventory stores and validate store access before locking a store. Historical movement and package calculations use the existing purchase workflow.

- Restore the Movement Schedule, Current Stock Balance and Period Report in the Inventory app. Read saved movements in physical units and retain both pending states in the schedule.
- Scope inventory operators to assigned stores and keep the existing purchase posting controls.

Files changed:

- ab_inventory/__init__.py
- ab_inventory/report/__init__.py
- ab_inventory/report/ab_inventory_balance_report.py
- ab_inventory/report/ab_inventory_balance_report.xml
- ab_inventory/report/ab_inventory_period_report.py
- ab_inventory/report/ab_inventory_period_report.xml
- ab_inventory/security/ir.model.access.csv
- ab_inventory/security/record_rules.xml
- ab_inventory/views/ab_inventory_movements.xml
- ab_inventory/views/menus.xml

- ab_inventory/__manifest__.py
- ab_inventory/changelog.d
- ab_inventory/i18n/ar.po
- ab_inventory/i18n/ar_001.po
- ab_inventory/models/__init__.py
- ab_inventory/models/ab_inventory_process.py
- ab_inventory/models/res_users.py
- ab_inventory/security/security_groups.xml
- ab_inventory/views/res_users_inventory.xml
