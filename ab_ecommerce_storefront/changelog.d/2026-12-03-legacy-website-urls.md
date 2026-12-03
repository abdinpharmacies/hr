# Legacy website URLs

## Recent relevant commits

### 0f6aaddc — Mohamed Fawzy — 2026-11-22

Original subject: `ab_ecommerce_storefront/IMP: publish approved storefront terms`

- Publish the reviewed storefront terms and their public page.

Files changed:

- `ab_ecommerce_storefront/controllers/contact.py`
- `ab_ecommerce_storefront/views/legal_templates.xml`

### 7dec9f7c — Mohamed Fawzy — 2026-10-13

Original subject: `ab_ecommerce_storefront/IMP: add interactive branch directory and map`

- Provide the public branch directory and map.

Files changed:

- `ab_ecommerce_storefront/views/branches_templates.xml`

## Current changes before commit:

- Restore `/store-locations` and `/terms-conditions` as canonical URLs, update internal links, and permanently redirect alternative storefront URLs, including legacy store and promotions links.
- Restore privacy, services and HR contact pages at their old URLs. Reuse the old privacy text, retain the service names without adding medical claims, and direct career enquiries to the original HR email.
- Maintain the new pages in the sitemap and verify English/Arabic rendering, canonical links, permanent redirects and query preservation.
- Append scoped POT references and Arabic translations in both catalogs; preserve existing entries and translations.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/changelog.d/2026-12-03-legacy-website-urls.md`
- `ab_ecommerce_storefront/controllers/contact.py`
- `ab_ecommerce_storefront/controllers/legacy_routes.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/tests/__init__.py`
- `ab_ecommerce_storefront/tests/test_legacy_urls.py`
- `ab_ecommerce_storefront/views/branches_templates.xml`
- `ab_ecommerce_storefront/views/layout.xml`
- `ab_ecommerce_storefront/views/legacy_pages.xml`
- `ab_ecommerce_storefront/views/legal_templates.xml`

Validation: targeted installation with `ar_001` loaded and targeted upgrade on `scratch_ab_legacy_urls_20261203`, ports 5069/5072; five HTTP tests passed, including Arabic/English headings and canonical sitemap URLs. Both Arabic catalogs passed `msgfmt --check-format`. The initial install without Arabic hit the existing `ab_website` language prerequisite. Production was not upgraded or restarted.
