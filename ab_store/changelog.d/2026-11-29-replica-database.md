# ab_store

8d9ff0b5 | erp19 | 2026-11-27 | ab_store/ FIX translation

- Updated the Arabic store translations.

Files changed:

- ab_store/i18n/ar.po
- ab_store/i18n/ar_001.po

Current changes before commit:

- Register the replica database model in the store addon so promotion programs can scope offers to replicas before Sales is installed.
- Supply the serial sequence, replica views and configuration action under their existing central XML IDs. Internal users can read replica definitions and system administrators can configure them.

Files changed:

- ab_store/__manifest__.py
- ab_store/changelog.d/2026-11-29-replica-database.md
- ab_store/data/ab_replica_db_sequence.xml
- ab_store/i18n/ar.po
- ab_store/i18n/ar_001.po
- ab_store/models/__init__.py
- ab_store/models/ab_replica_db.py
- ab_store/security/ir.model.access.csv
- ab_store/views/ab_replica_db.xml
