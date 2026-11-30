# Repeated upgrades after deleting legacy offers

Commit: `d15b0b15d80cbc0e8da80f535286c9d71bcc768c`
Author: Mohamed Fawzy
Date: 2026-11-30
Original subject: `ab_ecommerce_storefront/IMP: apply spreadsheet offers without loyalty programs`

- Import spreadsheet offers independently and prevent deleted legacy programs from being recreated.

Files changed:

- See `2026-11-30-direct-sheet-offers.md` for the complete preceding commit file list.

## Current changes before commit:

- Remove four obsolete XML writes referencing deleted legacy loyalty rules and rewards, fixing subsequent module upgrades after stale XML-ID cleanup.
- Preserve legacy record definitions and XML IDs, their no-recreation settings, and payment programs.
- Validate against the Odoo 19 XML schema. No UI strings, permissions or model fields change.
- Deployment verification requires two consecutive targeted upgrades with all three legacy programs absent.

Files changed:

- `data/storefront_loyalty_offers.xml`
- `changelog.d/2026-11-30-repeat-upgrade.md`
