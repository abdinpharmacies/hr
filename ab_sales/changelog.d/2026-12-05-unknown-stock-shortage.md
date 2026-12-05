b9f4412e4 | emadco88 | 2026-12-05 | ab_sales/ FIX huge online queries for balance
- Moved catalog browsing to Branch and kept live product checks on demand.

Current changes before commit:
- Require a shortage reason when checkout cannot verify stock and expose those lines for later batch reconciliation.

Files changed:
- ab_sales/models/local_shortage.py
- ab_sales/models/offline_inventory.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_balance_refresh.js
- ab_sales/static/src/pos/zz_pos_unavailable_reason_patch.js
- ab_sales/changelog.d/2026-12-05-unknown-stock-shortage.md
