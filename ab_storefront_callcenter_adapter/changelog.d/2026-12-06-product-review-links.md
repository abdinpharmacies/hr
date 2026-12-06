# 19.0.1.5.5 — Open products for callcenter order review

Developer: Alhassan Hossny

Previous relevant commit: 4de54926a0c5b07ec46aef5cc4971ad96ca17037 | Alhassan Hossny | 2026-11-24 | ab_storefront_callcenter_adapter/feat: open ecommerce orders after staff login

Current changes before commit:

- Add a staff-authenticated product-review route using the existing source/order UUID scope and the order line's product serial.
- Resolve to the website's actual ab_product ID and redirect to `/odoo/ecommerce-abdin-products/<id>`; never assume callcenter and website database IDs match.
- Require internal-user, order-read and product-read access without sudo. Reject missing/unrelated products, invalid identifiers and ambiguous results.
- Share the existing order lookup with View Order Status; retain private/no-store and no-referrer response headers.
- Increment the patch version. No translated source strings or business records changed. Website deployment is required before enabling the paired callcenter review links.

Validation:

- Two focused post-install tests passed on isolated `two_server_qa_20261123_store_validation`: remote product ID resolution, mismatched source/product, invalid serials, existing order-link behavior, public-user denial and order/product access denial.
- The older test database initially lacked recent ecommerce dependency fields. Upgraded the dependency using its clean committed source, preserving unrelated working-tree data edits, then reran successfully.
- Existing missing-filestore messages and unrelated schema warnings remain; final test result is 0 failures and 0 errors of 2 tests. Log: `/tmp/crm-product-review-store-synced-tests.log`.
- Repeated both focused tests after synchronizing existing upstream commits; both passed. Unrelated loyalty data changes were preserved byte-for-byte.
- Runtime packaging excludes development tests and caches. No production deployment performed.

Files changed:
- `ab_storefront_callcenter_adapter/__manifest__.py`
- `ab_storefront_callcenter_adapter/controllers/portal.py`
- `ab_storefront_callcenter_adapter/tests/__init__.py`
- `ab_storefront_callcenter_adapter/tests/test_product_review.py`
- `ab_storefront_callcenter_adapter/changelog.d/2026-12-06-product-review-links.md`
