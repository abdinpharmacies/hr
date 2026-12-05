7d17cceba | emadco88 | 2026-12-05 | ab_sales/ FIX sales on broken connection with central (sell whatever happens rule)

Current changes before commit:

- Display authorized Central balances without locking the store or warming the stock cache during a POS lookup. Keep access revocation and missing-product invalidation.
- Defer a busy scheduled snapshot refresh without advancing its cursor or retaining partial store locks.

Files changed:
- ab_sales/models/offline_inventory.py
- ab_sales/models/ab_product_inherit.py
- ab_sales/changelog.d/2026-12-05-stock-refresh-contention.md
