# Offer stock warning — 2026-12-02

## Current changes before commit:

- Explain why an offer cannot be published, list each product without available stock on its own line, and tell the user what to do next.
- Keep the existing stock decision and saved draft reason unchanged. Translate the new warning text in both Arabic catalogs.
- Cover the two-product warning layout and the error raised from a draft offer.

Files changed:

- `models/stock_availability.py`
- `tests/test_offer_sheet_import.py`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-02-offer-stock-warning.md`

Validation:

- Odoo 19 exported the target module POT successfully from the local development database.
- A read-only Odoo shell check rendered both sample products on separate lines with the recovery action.
- Both Arabic catalogs passed `msgfmt --check-format`; Python compilation and `git diff --check` passed.
- The focused Odoo test and an upgraded Arabic browser session have not been run.

## Recent relevant commit

Commit: `04b75198`
Author: Mohamed Fawzy
Date: 2026-12-01
Original subject: `ab_ecommerce_storefront/PERF: reduce catalog stock quantity calculations`

- Reduced stock quantity calculations while preserving the offer stock check.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
- `changelog.d/2026-12-01-catalog-capacity.md`
