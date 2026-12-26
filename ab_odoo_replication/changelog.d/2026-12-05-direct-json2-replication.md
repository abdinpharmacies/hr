Current changes before commit:

- Download configured masters and passive user reports over read-only JSON-2 with independent `server_address`, `server_db` and manually encrypted `server_api_key`. Preserve existing cursor and identity mappings; each concurrent import gets its own connection state.
- Accept legacy user-group field spelling on Odoo 19 and keep local login credentials out of user replication.
- Add an administrator-only encryption action for selected System Parameters; validate existing ciphertext without changing it.
- Verified the targeted upgrade, 34 module tests, Arabic action label, and a full download followed by an incremental archive over HTTPS between isolated Odoo databases.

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

99cf0789b | hager yasser | 2026-12-03 | ab_odoo_replication/FEAT: apply shared model replication policies

- Added shared gateway policy filtering to model replication.

Files changed:

- ab_odoo_replication/__manifest__.py
- ab_odoo_replication/changelog.d/2026-12-01-api-cycle.md
- ab_odoo_replication/models/ab_odoo_replication.py
- ab_odoo_replication/models/ab_odoo_replication_run.py
