# Mixed discount card summary

## Current changes before commit:

- Show the configured selection value as the discount percentage in mixed offer card summaries without applying numeric formatting to text.

Files changed:

- `models/storefront_offer.py`
- `changelog.d/2026-12-02-mix-summary-rate.md`

Validation:

- The initial focused upgrade ran 197 tests with one error in `test_mix_discount_accepts_repeated_and_mixed_collection_products`; this change addresses that error.
- The repeated targeted upgrade passed 197 tests with zero failures and zero errors on `scratch_ab_storefront_lazy_1202`.

## Recent relevant commit

Commit: `2ba93dce1ebb7446b89730b42673661a636e1249`
Author: Mohamed Fawzy
Date: 2026-12-02T14:14:33+02:00
Original commit subject: `ab_ecommerce_storefront/IMP: support grouped price offers and card text`

- Added grouped price offers and shared card text handling.

Files changed:

- `models/storefront_offer.py`
- `models/offer_order_policy.py`
- `models/website.py`
- `views/storefront_offer_views.xml`
