# 19.0.1.18.15 — Review products from incoming website orders

Developer: Alhassan Hossny

Previous relevant commit: 912a102b | Alhassan Hossny | 2026-12-06 | ab_crm_website/FIX: use distinct order and support font icons

Current changes before commit:

- Add a Review column with an eye link for each identifiable product in the incoming order table, opening a new tab with opener isolation.
- Build links from the manager-configured website origin, source UUID, order UUID and product serial. Preserve immutable incoming snapshots; enrich only display copies so historical orders also receive links.
- Show an inactive eye for delivery lines, missing/invalid serials or missing website link configuration.
- Translate the column and accessible eye labels in both Arabic catalogs, preserving existing translations.
- Requires website adapter 19.0.1.5.5 for authenticated order/product resolution. No production deployment performed.

Validation:

- One focused callcenter regression passed on isolated `crm_saved_replies_validation_20261206`: configured origins, old/new orders, product URLs, missing configuration, invalid/delivery lines, immutable snapshot and unauthorized reads.
- Backend XML/JavaScript and LTR/RTL CSS compiled; actual webclient translation dictionaries include all three labels in ar and ar_001. Both catalogs pass msgfmt.
- Six English/ar/ar_001 browser cases passed at narrow and desktop widths: Review column, translated accessible labels, eye icons, disabled rows and new-tab links. Arabic rendering visually inspected.
- Logs: `/tmp/crm-product-review-call-final.log`, `/tmp/crm-product-review-assets.log`. Local development regression: `tests/test_order_link.py`, excluded from runtime packages.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/models/order_link.py`
- `ab_crm_website/static/src/order.xml`
- `ab_crm_website/static/src/order.scss`
- `ab_crm_website/i18n/ar.po`
- `ab_crm_website/i18n/ar_001.po`
- `ab_crm_website/changelog.d/2026-12-06-product-review-links.md`
- `ab_crm_website/tests/test_order_link.py` (local development only)
