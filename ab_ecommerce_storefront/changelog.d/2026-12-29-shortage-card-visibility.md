# Storefront shortage card visibility — 2026-12-29

## Current changes before commit:

- Show products marked as storefront shortages as **Out of stock** on catalog cards, including the shop path that skips stock calculations.
- Keep matching published products in search results with their product-page links. Disable quick purchase and quantity controls using the existing sold-out presentation; restoring availability restores the normal card controls.
- Reuse the existing English source and Arabic translation **غير متوفر** in both catalogs. No stock quantities, prices, publication flags or stock filtering rules are changed.

Files changed:

- `views/homepage.xml`
- `changelog.d/2026-12-29-shortage-card-visibility.md`

## Validation

- Targeted upgrade of `ab_ecommerce_storefront,ab_shortage_qa` completed on the existing neutralized development database `codex_shortage_20261228`, using this checkout, `/tmp/ab_shortage_validation`, workers=0, cron threads=0, no HTTP and alternate ports 5069/5072.
- **3 tests passed, 0 failures, 0 errors**: full and partial catalog rendering in `en_US` and `ar_001`, preserved search visibility and product links, disabled purchase controls, restored availability, existing-cart rejection and unauthorized shortage changes. Rendering also asserts that catalog cards do not call the skipped stock calculation.
- XML parsing, `git diff --check`, and `msgfmt --check-format` for both Arabic catalogs passed. No user-facing strings were added or changed.
- QA source is retained outside the runtime addon under `outputs/validation/shortage-visibility-20261229/`; execution log: `/tmp/ab_shortage_visibility_verified_20261229.log`.
- Initial QA setup failed because its fixture base price differed from the source-product price; corrected the fixture and reran all three selected tests successfully.
- Existing snapshot warnings include absent historical filestore files, legacy schema constraints and a partially removed Telegram model. No interactive browser check, production upgrade or service restart was performed.

## Recent relevant commit

Commit: `af85fe21bc3d76176fa1d7fbabadb017a41223b0`
Author: Mohamed Fawzy
Date: 2026-12-06 16:43:41 +0200
Original subject: `ab_ecommerce_storefront/FIX: handle archived variants in product cards`

- Preserve the existing sold-out handling for archived variants while adding shortage visibility to the card.

Files changed:

- `views/homepage.xml`
