# Offer query cost — 2026-12-30

## Current changes before commit:

- Batch the active-product reads of applicable loyalty rules and rewards before evaluating candidate products, preserving native eligibility domains.
- Move existing price-card promotion/pricelist/date conditions into the search domain so excluded offers do not reach product evaluation.
- Preserve website/company/customer/pricelist scope, native price calculations, live stock checks and shortage enforcement.
- Add regressions for bounded query growth, future/expired/inclusive date boundaries, open date limits, direct grouped-offer exclusion, product/category/custom-domain alternatives, archived products and website/pricelist separation.
- Add a shortage regression covering zero storefront availability, unchanged physical stock and denied public re-enabling.
- Source UI strings, Arabic translations, database schema and permissions are unchanged.

Files changed:

- `models/website.py`
- `tests/__init__.py`
- `tests/test_offer_query_cost.py`
- `tests/test_stock_availability.py`
- `changelog.d/current.md`
- `changelog.d/2026-12-30-offer-query-cost.md`

## Measured result

Read-only SQL profiling on the isolated demo runtime and existing demo database, using the same public product and 691 applicable programs, reduced cold offer-detail queries from 1,401 to 24. The measured profiled duration changed from 2.354 s to 0.518 s and the result digest matched. These are scoped function measurements, not a production page-speed or capacity claim. No active demo or production code was replaced for the measurement; the candidate module was loaded from a separate temporary addon path.

## Validation

- A disposable local copy of the demo database was tested with the actual demo Odoo runtime and a network namespace allowing loopback only. Fixture-only replica policy and copied website defaults were normalized in that disposable copy.
- The broad suite ran 161 methods: 160 passed and one newly added archival fixture needed correction. The final focused run passed 11 methods with zero failures/errors, including the corrected fixture, direct-group period exclusion, Arabic/English catalog checks and shortage/stock/access behavior. Across these runs, 165 distinct methods passed in their latest execution.
- Both Arabic catalogs passed `msgfmt --check-format`; Python syntax, source loading and `git diff --check` passed. Source loading lists only the two existing standalone development scripts under `tools/`.
- The attempted clean installation exposed existing setup/data issues before tests could run; no fresh-install pass is claimed. Targeted upgrade on the restored test database succeeded. See `outputs/production-performance-20261230/OFFER-VALIDATION.md` for exact scope and limitations.

## Recent relevant commit

Commit: `50956691db9e86b1517ba8f7f03db42059f999dc`
Author: Mohamed Fawzy
Date: 2026-12-06 11:14:51 +0200
Original subject: `ab_ecommerce_storefront/PERF: skip unrelated offer stock checks`

- Avoided grouped-offer stock checks when the requested product set does not overlap the offer.
- Kept relevant collection members available to product cards.

Files changed:

- `models/website.py`
- `tests/test_sheet_promotion.py`
- `changelog.d/2026-12-06-catalog-offer-performance.md`
