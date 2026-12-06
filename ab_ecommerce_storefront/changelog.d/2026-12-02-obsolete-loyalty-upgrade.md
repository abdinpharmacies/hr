# Preserve archived loyalty records during upgrades

## Current changes before commit:

- Archive the obsolete gift-card and wallet programs without deleting linked loyalty-card history.
- Retain non-creating XML declarations for the old wallet program, rule, and reward so Odoo's upgrade cleanup does not delete required historical records.
- Keep the associated purchase products unpublished and unavailable for sale.
- Allow the storefront upgrade to complete and restore the missing offer-deletion database field used by homepage pricing.

Files changed:

- `ab_ecommerce_storefront/data/storefront_loyalty_offers.xml`
- `ab_ecommerce_storefront/changelog.d/2026-12-02-obsolete-loyalty-upgrade.md`

Validation:

- XML parsing, archive-only cleanup assertions, and `git diff --check` passed.
- Backed up local `e_commerce` before upgrading. Targeted storefront upgrade completed with exit status 0; HTTP, cron, and queue workers were disabled for the upgrade process.
- Verified both obsolete programs are archived and their purchase products hidden/non-saleable; the linked card remains intact.
- Sales orders/lines, stock moves/quants, and loyalty-card counts match the pre-upgrade snapshot. The upgrade added the required Storefront Group Offer Discount product from the existing module data.
- Live `/`, `/en`, `/ar`, `/shop`, `/en/shop`, `/ar/shop`, and `/web/login` returned HTTP 200 after the registry reload.
- No user-facing text changed; existing English and Arabic translation entries are unchanged.

## Recent relevant commit

Commit: `c2f8cd62623266069bf04f3799f989738b73e9e0`
Author: Mohamed Fawzy
Date: 2026-12-01
Original commit subject: `ab_ecommerce_storefront/REM: remove default gift card and wallet programs`

- Removed default gift-card and wallet programs and hid their purchase products.
- The unconditional program deletion failed on databases retaining wallet cards; the current change archives those programs instead.

Files changed:

- `ab_ecommerce_storefront/data/storefront_loyalty_offers.xml`
- `ab_ecommerce_storefront/changelog.d/2026-12-01-remove-gift-wallet.md`
