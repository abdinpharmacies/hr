e53175c7 | demo-erp19 | 2026-12-31 09:41:29 +0000 | ab_inventory_report/init

- Introduced branch inventory balances, status filters, expandable batches and Excel downloads for report viewers.

Files changed:

- ab_inventory_report/__init__.py
- ab_inventory_report/__manifest__.py
- ab_inventory_report/changelog.d
- ab_inventory_report/i18n/ar.po
- ab_inventory_report/i18n/ar_001.po
- ab_inventory_report/models/__init__.py
- ab_inventory_report/models/inventory_report.py
- ab_inventory_report/security/ir.model.access.csv
- ab_inventory_report/security/record_rules.xml
- ab_inventory_report/security/security_groups.xml
- ab_inventory_report/static/src/batches.js
- ab_inventory_report/static/src/batches.xml
- ab_inventory_report/views/menus.xml

Current changes before commit:

- Save named report templates permanently with their creator and filters. Each run uses current branch inventory.
- Let report viewers run, export, or duplicate shared templates. Only creators can modify or delete their originals.
- Find templates by name, owner or My Reports. Keep earlier private temporary reports separate.
- Correct the pivot stylesheet so Odoo can compile the branch comparison layout.
- Compare inventory by product and branch in a reversible pivot with 100 products per page.
- Remove the batch number filter and batch breakdown. Apply the balance filter to the net quantity per product, branch and status.
- Show sales units only on screen and in Excel. Round quantities to two decimal places and mark unverifiable conversions as unavailable.
- Export a single plain Excel worksheet with product, status, sales unit and branch columns. Include all matching products without hidden data, formulas, external links or pivot caches.

Files changed:

- ab_inventory_report/__manifest__.py
- ab_inventory_report/changelog.d
- ab_inventory_report/i18n/ar.po
- ab_inventory_report/i18n/ar_001.po
- ab_inventory_report/models/__init__.py
- ab_inventory_report/models/inventory_report.py
- ab_inventory_report/models/pivot.py
- ab_inventory_report/models/pivot_excel.py
- ab_inventory_report/models/report_template.py
- ab_inventory_report/security/ir.model.access.csv
- ab_inventory_report/security/record_rules.xml
- ab_inventory_report/static/src/batches.js
- ab_inventory_report/static/src/batches.xml
- ab_inventory_report/static/src/pivot.js
- ab_inventory_report/static/src/pivot.scss
- ab_inventory_report/static/src/pivot.xml
- ab_inventory_report/views/menus.xml
