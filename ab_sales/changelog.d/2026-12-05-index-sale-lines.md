4aaf482bd | emadco88 | 2026-12-05 | ab_sales: migrate return origins to local sale IDs and preserve E-Plus invoice numbers
- Linked returns to their original local sales.

Current changes before commit:
- Index invoice lines by header so checkout can retrieve one bill without scanning historical lines.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/models/ab_sales_line.py
- ab_sales/changelog.d/2026-12-05-index-sale-lines.md
