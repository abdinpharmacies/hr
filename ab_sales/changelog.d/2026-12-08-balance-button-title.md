# Balance button accessibility

Developer: Alhassan Hossny

Previous module commit: c7e374bb | Alhassan Hossny | 2026-12-01 | ab_sales/FIX: enforce trusted TLS for branch RPC connections

Current changes before commit:

- Give the icon-only product balance button a translated title so Odoo view validation does not warn for the base and inherited views.

Validation:

- Targeted local `callcenter` upgrade of `ab_product`, `ab_sales`, and `ab_crm_sales_workspace` loaded the affected views with no view context warnings or errors. No tests were run.

Files changed:
- `ab_sales/views/sales_header.xml`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/changelog.d/2026-12-08-balance-button-title.md`
