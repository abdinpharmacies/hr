# 19.0.1.18.16 — Direct website product review URLs

Developer: Alhassan Hossny

Previous relevant commit: 787907f6 | Alhassan Hossny | 2026-12-06 | ab_crm_website/FEAT: review products from incoming orders

Current changes before commit:

- Link Review eyes directly to the configured website origin plus `/odoo/ecommerce-abdin-products/<backend_product_id>`.
- Use the website's authoritative product ID, never its catalog serial or a callcenter-local database ID.
- Accept the optional positive integer product ID in incoming line data. Reject invalid values without changing the protocol version or accepting malformed identifiers.
- Historical order cards may obtain a missing product ID from an unambiguous matching serial in the same order's latest received snapshot. Stored event snapshots remain unchanged.
- Keep unavailable links inactive until an authoritative product ID arrives; remove reliance on the undeployed product-review resolver.
- Existing direct Odoo URLs retain the product destination through website login. No translated UI strings changed.

Validation:

- Focused isolated receiver test passed for direct ID 14838 versus serial 25922, historical-card enrichment, immutable input, missing configuration and denied reads.
- Paired website tests passed for ID transmission, invalid-ID rejection, delivery exclusion and successful-login return to the original direct product URL.
- Public unauthenticated GET of the user's exact production product URL reached the login form with the same product path in its redirect input. No credentials submitted or production data changed.
- Six English/Arabic browser cases passed with direct product URLs and safe new-tab links.
- Existing cards need a refreshed website order revision after deploying website adapter 19.0.1.5.6. No production rollout or revision publication performed.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/models/order_link.py`
- `ab_crm_website/protocol.py`
- `ab_crm_website/changelog.d/2026-12-06-direct-product-review.md`
- `ab_crm_website/tests/test_order_link.py` (local development only)
