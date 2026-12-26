Current changes before commit:

- Include wallets after stores in the default jobs when the wallet model is installed.

Files changed:
- ab_odoo_replication/__manifest__.py
- ab_odoo_replication/changelog.d/2026-12-05-ordinary-wallet-replication.md
- ab_odoo_replication/models/ab_odoo_replication_run.py
- ab_odoo_replication/views/cron_ab_odoo_replication.xml

5176e074f | emadco88 | 2026-12-05 | ab_odoo_replication/ FIX compatible with the new keys

- ab_odoo_replication/ FIX compatible with the new keys.

Files changed:
- ab_odoo_replication/README.md
- ab_odoo_replication/__manifest__.py
- ab_odoo_replication/changelog.d/2026-12-05-direct-json2-replication.md
- ab_odoo_replication/i18n/ar.po
- ab_odoo_replication/i18n/ar_001.po
- ab_odoo_replication/models/__init__.py
- ab_odoo_replication/models/ab_odoo_replication.py
- ab_odoo_replication/models/ab_odoo_replication_reports.py
- ab_odoo_replication/models/ab_odoo_replication_run.py
- ab_odoo_replication/models/ir_config_parameter.py
- ab_odoo_replication/models/replication_connection.py
- ab_odoo_replication/security/parameter_encryption.xml
- ab_odoo_replication/tests/test_replication_override.py
