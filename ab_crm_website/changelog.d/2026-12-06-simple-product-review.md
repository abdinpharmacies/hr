# 19.0.1.18.17 — Simple product review links from the existing catalog

Developer: Alhassan Hossny

Previous relevant commit: d5fcf72e | Alhassan Hossny | 2026-12-06 | ab_crm_website/FIX: link directly to website product records

Current changes before commit:

- Resolve each received product serial against the existing readable Abdin catalog in one batched lookup per displayed order.
- Build a normal direct link to the configured website origin plus `/odoo/ecommerce-abdin-products/<product id>`; retain the existing eye, new-tab behavior and website login return.
- Remove the backend_product_id payload dependency and latest-snapshot fallback. Existing orders require no republication or new metadata.
- Avoid guessing for unmatched or duplicate serials; exclude delivery rows. Do not mutate snapshots or bypass catalog/order read access.
- This simple integration uses the shared catalog IDs in this deployment. The user's Dove example maps serial 25922 to ID 14838. Of 48 production order/catalog pairs, 44 match the local website catalog exactly; four newer records are absent from that local website copy and cannot be cross-checked there.
- No website adapter upgrade is needed to enable this approach. The earlier website payload additions are reverted separately. No production rollout performed.

Validation:

- Targeted upgrade and focused receiver regression passed on isolated `crm_saved_replies_validation_20261206`: existing/new orders without extra IDs, direct catalog URL, immutable inputs, invalid/oversized serials, delivery exclusion, ambiguous catalog matches, missing origin and denied order reads.
- Log: `/tmp/crm-simple-product-review-tests.log`; 0 failures/errors of 1 test.
- Read-only production check: all 48 product lines have exactly one catalog match; no unmatched or ambiguous serials.
- Read-only local verification generated 40 direct links from existing snapshots and confirmed serial 25922 resolves to the user's exact `/odoo/ecommerce-abdin-products/14838` URL. Two legacy lines have an empty serial and remain unavailable. No data was changed.
- Existing direct-link browser/login checks still apply because the template and target URL format are unchanged. Runtime packages exclude development tests and caches.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/models/order_link.py`
- `ab_crm_website/protocol.py`
- `ab_crm_website/README.md`
- `ab_crm_website/changelog.d/2026-12-06-simple-product-review.md`
- `ab_crm_website/tests/test_order_link.py` (local development only)
