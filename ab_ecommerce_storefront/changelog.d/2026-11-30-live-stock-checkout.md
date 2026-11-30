# Live product stock and checkout during inventory sync

## Current changes before commit:

- Refresh stock through Odoo's existing product combination request when a published product page opens or its combination changes. Query only mapped Eplus item IDs, total the authorized active sale-enabled stores, convert small units through the existing product helper, and retain Odoo free-stock and cart-hold limits.
- Respect the configured replica's allowed sale stores when available. For the current aggregate storefront without replica scope, use active sale-enabled stores as requested. Never expand an explicitly configured empty store list.
- Recheck all synchronized cart products in one external read before confirmation. Reuse results only within the current database transaction; do not add a global cache or hash table.
- Accept successfully updated/unchanged cart-product lines in the latest inventory job when that job is running or done. Continue rejecting missing, pending or failed product lines, failed/cancelled jobs, other warehouses, insufficient native stock and unsuccessful native reservations.
- Read Eplus with parameterized item/store predicates and committed-read semantics, without NOLOCK or index hints. Apply short client connection/query timeouts and restore the pooled connection's query timeout afterwards. Do not write Eplus, snapshots or inventory quantities when a page is viewed.
- Keep the previous locally validated availability when the source is unavailable, with a server warning. A successful read with no matching stock returns zero rather than the stale snapshot.
- Reuse existing local item/product and item/store indexes; no index or schema changes were introduced. SQL Server index discovery could not complete because the configured BConnect hosts were unreachable.
- Complete unit/price fixtures in the existing reservation and stock-availability tests so they exercise real available quantities under the current conversion and price validation rules.

Files changed:

- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/live_stock.py`
- `ab_ecommerce_storefront/models/product_template.py`
- `ab_ecommerce_storefront/models/stock_availability.py`
- `ab_ecommerce_storefront/models/cart_hold.py`
- `ab_ecommerce_storefront/tests/__init__.py`
- `ab_ecommerce_storefront/tests/test_live_stock.py`
- `ab_ecommerce_storefront/tests/test_checkout_reservation.py`
- `ab_ecommerce_storefront/tests/test_stock_availability.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-live-stock-checkout.md`

Validation:

- Fresh install and targeted upgrade on isolated `scratch_live_stock_20261130`, HTTP/gevent ports 5896/5897, workers and cron disabled. Arabic was activated before the website dependency setup.
- Final run: 69 tests passed with zero failures/errors. Coverage includes anonymous combination output, unit conversion, local stock and display caps, zero-stock reads, source failure, store scope, publication/website/company isolation, private RPC denial, parameter binding and timeout restoration, batch reads, incomplete sync, COD replay and native reservation failures.
- Evidence: `/tmp/ab_live_stock_final_tests.log`. Earlier failed runs exposed incomplete existing unit/price fixtures; these were corrected and the full selected group rerun.
- Both Arabic catalogs pass `msgfmt --check-format`. No user-facing source text was added or changed; the existing reservation error and its translations are preserved.
- Python AST parsing, module import registration and diff whitespace checks pass. The only unimported files are the existing standalone operational tools.
- Existing view warnings concern icon accessibility and class-based XPath in unchanged views. Source-unavailable and missing branch-name warnings in tests are intentionally simulated failure paths.
- The direct Eplus connection remains unverified because the configured source hosts were unavailable. No named-database module upgrade or stock/pricing business operation was performed for validation.
- Read-only validation on local `ecom19` passed the reservation guard for draft order `S00397`, with available quantities 53 and 15 for its two stock products. The order was not confirmed or changed. Evidence: `/tmp/ab_live_stock_order_check.log` and `/tmp/ab_live_stock_order_check.py`.
- Reloaded Odoo through its supported HUP mechanism to apply the Python-only change. Public login and the existing product combination endpoint both returned HTTP 200; product 36362 returned `free_qty=15` and availability enabled. The runtime log confirms the new live-read path and its source-unavailable fallback. No database upgrade was needed.
- Removed the isolated scratch database and its temporary filestore after validation.

## Recent relevant commit

- Commit: `600e810b240a1bc524ea218d357a88b67bcf6e2f`
- Author: Mohamed Fawzy
- Date: 2026-11-24
- Original subject: `ab_ecommerce_storefront/FIX: translate the description source on discount choices`
- Translate the Description source label in offer discount choices.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
