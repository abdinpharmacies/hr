# Catalog capacity — 2026-12-01

## Current changes before commit:

- Reduce catalog inventory work to current free quantities using grouped stock quants and native warehouse domains and unit rounding.
- Preserve first-variant selection, E-Plus visibility checks, caller ordering, cart holds and public result permissions.
- Use native quantity computation for historical, lot/owner/package, expiry, purchasing suggestion and manufacturing contexts.
- Add reservation, warehouse, rounding, historical and public-access regression coverage; accept the existing English URL prefix in the catalog navigation test.
- No UI strings, schema changes, inventory writes or persistent quantity cache.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_stock_availability.py`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-01-catalog-capacity.md`

Validation:

- Isolated clone targeted upgrade: 42 focused catalog/stock tests plus 4 hold/isolation tests passed, zero failures/errors.
- Five unrelated full integration refresh scenarios excluded from the focused run; the initial broad run was stopped during a large snapshot refresh.
- Full-clone native-versus-optimized comparison: 31,295 products, zero quantity mismatches.
- Both Arabic translation catalogs passed `msgfmt --check-format`; no translations changed.
- Warm single-request measurements: approximately 2.25s before, 1.84s after; not a capacity guarantee.
- cProfile instrumented availability calculation: 3.686s before, 2.234s after. Profiling overhead prevents direct comparison with load-test latency.

## Recent relevant commits

### f8b39f775459e34efa59e73e094c6be16d2da82b

- Author: Mohamed Fawzy
- Date: 2026-12-01 10:56:26 +0200
- Original subject: `ab_ecommerce_storefront/IMP: make Arabic the default storefront language`
- Make Arabic the storefront default; English URLs carry `/en`.

Files changed:

- `__manifest__.py`
- `data/storefront_language.xml`
- `changelog.d/2026-12-01-default-arabic.md`

### 81f64900aef19065a4459166f0783fa66ff39e89

- Author: Mohamed Fawzy
- Date: 2026-11-30 12:27:34 +0200
- Original subject: `ab_ecommerce_storefront/IMP: refresh live stock and allow synchronized carts during inventory jobs`
- Relevant stock-availability change: bound displayed quantities by authoritative live stock and configured visibility limits.

Files changed (relevant to this capacity change):

- `models/stock_availability.py`
