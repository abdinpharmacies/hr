# Arabic storefront default

## Current changes before commit:

- Make Arabic (`ar_001`) the default language of the main storefront through native website configuration.
- Activate Arabic and add it to the storefront languages without replacing existing language choices.
- Keep explicit English selection and visitors' previously selected language supported by native Odoo routing.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/data/storefront_language.xml`
- `ab_ecommerce_storefront/changelog.d/2026-12-01-default-arabic.md`

Validation:

- Loaded the new data file through Odoo 19's XML converter in both install and update modes on the local `ecom19` database; Arabic is the default, English remains available, existing languages are preserved and other website defaults are unchanged.
- Applied the configuration and signaled cache invalidation through Odoo without restarting the running service.
- Fresh HTTP requests to `/` return `lang="ar-001"`, `dir="rtl"`, and Arabic in the header language selector. `/en` returns `lang="en-US"`, `dir="ltr"`, and English in the selector.
- Both Arabic catalogs pass `msgfmt --check-format`. No user-facing strings were added or changed.
- The XML file is registered in the manifest. The trace helper reports only the two existing standalone authentication tools as unimported.
- A complete module install/upgrade and full test suite were not run; validation covered the changed configuration through the real XML loader and running storefront.

## Recent relevant commit

Commit: `0f6aaddc68297127ce1a7cc85d48bc223921c09a`
Author: Mohamed Fawzy
Date: 2026-11-22
Original commit subject: `ab_ecommerce_storefront/IMP: publish approved storefront terms`

- Updated the storefront header's terms link in the layout that also hosts the native language selector.

Files changed:

- `ab_ecommerce_storefront/views/layout.xml`
