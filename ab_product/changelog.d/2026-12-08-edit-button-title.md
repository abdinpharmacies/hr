# Product edit button accessibility

Developer: Alhassan Hossny

Previous module commit: 6ea68905 | Alhassan Hossny | 2026-12-01 | ab_product/REMOVE: exclude development tests from production delivery

Current changes before commit:

- Give the icon-only product edit button a translated title so Odoo view validation does not warn for its base and inherited views.
- Add Arabic catalogs for the title.

Validation:

- Targeted local `callcenter` upgrade of `ab_product`, `ab_sales`, and `ab_crm_sales_workspace` loaded the affected views with no view context warnings or errors. No tests were run.

Files changed:
- `ab_product/views/ab_product.xml`
- `ab_product/i18n/ar.po`
- `ab_product/i18n/ar_001.po`
- `ab_product/changelog.d/2026-12-08-edit-button-title.md`
