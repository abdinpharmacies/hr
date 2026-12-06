# 19.0.1.5.6 — Send product IDs for direct review links

Developer: Alhassan Hossny

Previous relevant commit: 45c75df9 | Alhassan Hossny | 2026-12-06 | ab_storefront_callcenter_adapter/FEAT: resolve order product review links

Current changes before commit:

- Include the website ab_product record ID as backend_product_id on each product line in newly captured/published order snapshots, excluding delivery lines.
- Validate the optional ID as a positive integer while retaining compatibility with older snapshots.
- Remove the unnecessary backend-product resolver and restore the unchanged original View Order Status controller.
- Direct `/odoo/ecommerce-abdin-products/<id>` links use existing website authentication and product access controls, preserving the destination after login.
- Existing orders can receive these IDs through the existing authorized Publish Callcenter Revision action. Do not rewrite immutable event evidence or automatically replay messages.

Validation:

- Two focused tests passed on isolated `two_server_qa_20261123_store_validation`: authoritative product ID differs from serial; payload validation rejects invalid IDs; delivery rows omit the ID; successful login returns to the exact direct product URL.
- Log: `/tmp/crm-direct-product-store-tests.log`. No test failures/errors; existing missing-filestore messages remain unrelated.
- Public logged-out check of the user's product URL confirmed the login form preserves the product redirect. No production login, rollout or order revision publication performed.
- Runtime packages exclude tests/caches. Unrelated loyalty-data work is preserved.

Files changed:
- `ab_storefront_callcenter_adapter/__manifest__.py`
- `ab_storefront_callcenter_adapter/models/adapter.py`
- `ab_storefront_callcenter_adapter/protocol.py`
- `ab_storefront_callcenter_adapter/controllers/portal.py`
- `ab_storefront_callcenter_adapter/tests/test_product_review.py`
- `ab_storefront_callcenter_adapter/changelog.d/2026-12-06-direct-product-review.md`
