# 19.0.1.5.7 — Revert unnecessary product-review payload changes

Developer: Alhassan Hossny

Previous relevant commit: 0fc2aebc | Alhassan Hossny | 2026-12-06 | ab_storefront_callcenter_adapter/FIX: include direct product review IDs

Current changes before commit:

- Remove the backend_product_id field and its extra validation from order snapshots.
- Remove the associated product-review payload tests; restore the existing test imports.
- Preserve the original View Order Status controller and all unrelated website work.
- Callcenter now creates simple direct product links from its existing shared catalog; this website cleanup is not a prerequisite for those links. No order revisions are republished.

Validation:

- Runtime controller, snapshot implementation, protocol and test imports match their versions before the product-review work byte-for-byte.
- Callcenter's focused regression passes with original snapshots containing only serials, without requiring this cleanup to be installed on Website.
- Runtime packaging excludes tests/caches. No production changes performed.

Files changed:
- `ab_storefront_callcenter_adapter/__manifest__.py`
- `ab_storefront_callcenter_adapter/models/adapter.py`
- `ab_storefront_callcenter_adapter/protocol.py`
- `ab_storefront_callcenter_adapter/tests/__init__.py`
- `ab_storefront_callcenter_adapter/tests/test_product_review.py` (removed)
- `ab_storefront_callcenter_adapter/changelog.d/2026-12-06-revert-product-review-payload.md`
