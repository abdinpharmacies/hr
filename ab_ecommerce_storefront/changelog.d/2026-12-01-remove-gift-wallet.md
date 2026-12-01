# Remove default gift-card and wallet programs

## Current changes before commit:

- Remove automatic creation of the website wallet top-up program and its rule/reward.
- Remove the two explicitly identified, unused default gift-card and wallet programs through native Odoo ORM operations, archiving them before deletion as required by Odoo.
- Unpublish their two purchase products and disable sales while preserving both product records and prices.
- Use optional XML-ID lookups so later upgrades succeed when the programs have already been removed. Keep the cleanup scoped to these two XML IDs.
- Leave existing translations and unrelated programs unchanged.

Files changed:

- `ab_ecommerce_storefront/data/storefront_loyalty_offers.xml`
- `ab_ecommerce_storefront/changelog.d/2026-12-01-remove-gift-wallet.md`

Validation:

- Read-only production checks found exactly the two requested programs, each with zero cards and zero points; both related products were published and saleable.
- Loaded the changed XML in install and update modes inside a rolled-back local transaction: both programs were removed, both products remained present and became unpublished/non-saleable, and the total product count did not change.
- Repeated loading with both programs absent passed. This checks the changed data loader, not a complete fresh database installation.
- XML schema, diff whitespace and both Arabic catalogs pass. No user-facing strings were added or changed.
- No protected business records, stock quantities or prices are deleted or modified. Native loyalty-card foreign keys restrict deletion of a program with cards.

## Recent relevant commit

Commit: `8ff9372023d8c9925c47ee6084410a8d374c8cad`
Author: Mohamed Fawzy
Date: 2026-11-30
Original commit subject: `ab_ecommerce_storefront/FIX: allow repeated upgrades after deleting legacy offers`

- Removed legacy post-processing that referenced previously deleted loyalty configuration.

Files changed:

- `ab_ecommerce_storefront/data/storefront_loyalty_offers.xml`
