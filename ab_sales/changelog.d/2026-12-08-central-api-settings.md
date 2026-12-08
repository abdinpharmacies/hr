026b338a | demo-erp19 | 2026-12-08 | ab_sales/ UPD preserve Branch record IDs and capture unmapped metadata

Current changes before commit:

- Settings administrators inherit Sales Stock API Poster and its Reader role. The enrolled API principal and store/company scope still apply.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-central-api-settings.md
- ab_sales/security/groups_sales.xml
- tools/migrate19_store_native.py

Live verification: Verified both effective stock API roles on the configured Central principal for Branch 78, store 1.
