# Remove legacy imported offers without deleting loyalty history

## Recent relevant commit

Commit: `d9c4d9cbc5d7d1a48229e547f4b09f4f6c162126`
Author: Mohamed Fawzy
Date: 2026-11-30
Original subject: `ab_ecommerce_storefront/IMP: apply one group offer per order and retain usage history`

- Retain confirmed benefits when removing storefront offers and allow removal from the combined offer list.

Files changed relevant to this fix:

- `models/offer_overview.py`
- `models/storefront_offer.py`
- `tests/test_storefront_offers.py`

## Current changes before commit:

- Remove legacy spreadsheet offers from the combined list by marking their programs inactive and deleted, preserving coupons and confirmed order benefits.
- Reuse the existing archival operation, which validates the current company, website, manager permissions and generated discount service before its scoped elevation.
- Keep direct deletion for manual offers and review drafts, retaining their existing business rules.
- Add regressions for legacy coupons, confirmed totals and order lines, mixed selection, denied actors, company isolation and rejection of an ordinary product used as a reward service.

Files changed:

- `models/offer_overview.py`
- `tests/test_storefront_offers.py`
- `changelog.d/2026-11-30-legacy-offer-deletion.md`

Validation:

- Fresh module installation completed on isolated `scratch_offer_delete_20261130`, ports 5969/5972, workers and cron disabled. No live integrations were configured.
- Final targeted upgrade: 13 deletion tests passed, zero failures/errors. The first test run identified the required guarded archive path and an incomplete foreign-company fixture; both were corrected before the passing run.
- An earlier prefix-only selector matched no tests and counts only as installation evidence. Final selection names all 13 test methods explicitly.
- Python parsing, both Arabic catalogs with `msgfmt --check-format`, import/load checks and diff whitespace checks pass. No user-facing strings or schema changed; no live database upgrade is required for this fix.
- Existing warnings concern duplicate Company labels, class-based XPath selectors, a deprecated testimonial translation reference and unrelated dependency metadata. The final run contains no ERROR/CRITICAL entries.
- Two existing standalone operational tools remain intentionally outside module imports. No project linter is configured for this addon.
- Evidence: `/tmp/ab_offer_delete_qa/context.md` and `/tmp/ab_offer_delete_qa/final_tests.log`.
