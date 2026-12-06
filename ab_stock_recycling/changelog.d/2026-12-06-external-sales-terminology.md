Current changes before commit:

- Clarify external supplier and region labels and the product reference required for stock lines.

Files changed:
- ab_stock_recycling/changelog.d/2026-12-06-external-sales-terminology.md
- ab_stock_recycling/i18n/ar.po
- ab_stock_recycling/i18n/ar_001.po
- ab_stock_recycling/models/ab_stock_recycling_header.py
- ab_stock_recycling/views/abdin_eplus_ab_region.xml
- ab_stock_recycling/views/abdin_eplus_ab_supplier.xml

3db5d596c | emadco88 | 2026-07-28 | INIT commit pos19

- Introduced the addon.

Files changed:
- ab_stock_recycling/__init__.py
- ab_stock_recycling/__manifest__.py
- ab_stock_recycling/controllers/__init__.py
- ab_stock_recycling/controllers/ab_stock_recycling_need_files.py
- ab_stock_recycling/controllers/zipped_excels_examples.py
- ab_stock_recycling/models/__init__.py
- ab_stock_recycling/models/ab_stock_recycling_dist.py
- ab_stock_recycling/models/ab_stock_recycling_excluded_item.py
- ab_stock_recycling/models/ab_stock_recycling_header.py
- ab_stock_recycling/models/ab_stock_recycling_line.py
- ab_stock_recycling/models/ab_stock_recycling_need.py
- ab_stock_recycling/models/ab_stock_recycling_overstock_sql.py
- ab_stock_recycling/models/ab_stock_recycling_to_cycle.py
- ab_stock_recycling/reports/__init__.py
- ab_stock_recycling/reports/export_xlsx.py
- ab_stock_recycling/reports/xlsx_overstock_no_need.xml
- ab_stock_recycling/security/ir.model.access.csv
- ab_stock_recycling/security/record_rules.xml
- ab_stock_recycling/security/security_groups.xml
- ab_stock_recycling/static/description/icon.png
- ab_stock_recycling/templates/ab_stock_recycling_excluded_item_report.xml
- ab_stock_recycling/views/00_menus.xml
- ab_stock_recycling/views/ab_stock_recycling_dist.xml
- ab_stock_recycling/views/ab_stock_recycling_excluded_item.xml
- ab_stock_recycling/views/ab_stock_recycling_header.xml
- ab_stock_recycling/views/ab_stock_recycling_line.xml
- ab_stock_recycling/views/ab_stock_recycling_need.xml
- ab_stock_recycling/views/ab_stock_recycling_to_cycle.xml
- ab_stock_recycling/views/abdin_eplus_ab_region.xml
- ab_stock_recycling/views/abdin_eplus_ab_supplier.xml
