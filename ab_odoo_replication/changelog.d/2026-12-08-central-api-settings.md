ba23afaa | emadco88 | 2026-12-06 | ab_odoo_replication/ UPD add ab_sales_cashier_account to the schema

Current changes before commit:

- Read the source URL, database and encrypted key from the replication namespace. The same explicitly configured credential can be used for Sales; the replication connector remains read-only.

Files changed:

- ab_odoo_replication/README.md
- ab_odoo_replication/__manifest__.py
- ab_odoo_replication/changelog.d/2026-12-08-central-api-settings.md
- ab_odoo_replication/i18n/ar.po
- ab_odoo_replication/i18n/ar_001.po
- ab_odoo_replication/models/replication_connection.py
- ab_odoo_replication/tests/test_replication_override.py
- tools/api_cycle/verify_parameter_encryption.py

Live verification: Both the configured replication credential and the Sales credential read the existing Central store. Stored credentials were preserved, and the superseded parameters were removed.
