# Processing orders after warehouse completion

## Current changes before commit:

- Include orders with completed warehouse dispatch in the In Processing card count and order list while customer delivery is pending.
- Keep orders whose picking has started in the same bucket and remove delivered orders through the existing operational status.
- Add regression coverage for warehouse completion, card/list agreement, customer delivery and denied public access.
- Preserve company filtering, normal-user record rules and existing English/Arabic labels.

Files changed:

- `models/order_overview.py`
- `tests/test_checkout_reservation.py`
- `changelog.d/2026-12-06-processing-orders.md`

## Validation

- Installed the module in isolated database `scratch_sf_processing_20261206` on ports 5169/5172, with cron and queue workers disabled. The first attempt stopped in existing `ab_website` setup because `ar_001` was inactive; loading that language in the scratch database allowed installation to finish.
- Selected reservation, warehouse-completion and public-access tests passed: 0 failures, 0 errors of 3 tests. The successful run has no ERROR/CRITICAL entries. Existing duplicate-label warnings concern Company on contact messages and Discount Type/Discount Percentage on offers.
- Python AST, diff whitespace checks and both Arabic catalogs passed validation. Existing field labels differ at runtime between `en_US` and `ar_001`; no user-facing strings changed.
- Removed the scratch database, its filestore and temporary credential configuration. Logs remain in `/tmp/ab-storefront-processing-20261206/`.
- Full module suite, browser interaction and deployment were not performed. The active Odoo database and process were not changed.

## Recent relevant commit

Commit: `653fc7c4025e2f0f9bd3c188ca4eff8c2e519222`
Author: Mohamed Fawzy
Date: 2026-11-15
Original subject: `ab_ecommerce_storefront/FIX: advance orders when picking starts`

- Keep reserved orders in New Orders until warehouse picking begins.
- Align call center filters and tracking stages with warehouse picking.

Files changed:

- `models/order_overview.py`
- `models/sale_order.py`
- `tests/test_checkout_reservation.py`
- `views/call_center_order_views.xml`
