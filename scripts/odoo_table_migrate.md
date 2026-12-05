# Odoo 19 master-table migration

Use `odoo_table_migrate.py` to copy `ab_replica_db`, `ab_employee_access`, or both into **empty** tables on another installation. This is a stored-data copy between matching Odoo schemas, not an ORM import or a merge. Both addons must be at compatible revisions. Do not use it to add a replica to a populated replica list.

## Run

On each host put the script in a private directory writable by the Linux account that owns the database. It needs Python 3 and `psycopg2` (available in the Odoo virtual environment). Run it from that directory, for example:

```bash
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python ./odoo_table_migrate.py
```

Use a local PostgreSQL Unix socket with peer authentication. `PGHOST` can select another socket directory and `PGPORT` another local port. The script does not ask for a database password or switch Linux users.

1. On the source choose `pull`, enter the peer user, actual database name, space-separated models, and JSON filename. The default models are `ab_replica_db ab_employee_access`. The export uses a single read-only snapshot and includes archived records.
2. Transfer the completed JSON privately to the destination. It contains all stored fields, including employee POS PINs. Keep mode `0600` and make it readable by the destination peer user.
3. On the destination choose `push`, enter the destination database, select the **same model set** and the transferred file. Choose `validate` (default) to check the file, schema, dependencies, staged rows, and target emptiness without changing destination records.
4. Before applying, back up the destination and stop its Odoo processes and queue workers. Run again, choose `push` at both prompts and type the exact confirmation `PUSH <destination_database>`. The utility locks and rechecks every selected target, imports in one transaction, and advances the record ID and replica serial sequences where needed.
5. Restart destination workers after a successful import and verify a replica's stores and an employee profile's assignments. If validation or import fails, correct the reported prerequisite and rerun. Existing rows are never replaced or deleted.

Each host keeps separate pull/push defaults in `.odoo_table_migrate.cache.json` beside the script. The JSON path is cached as an absolute path; a newly entered relative path is resolved from the current working directory. The cache contains only the user, database, models, and path. No mode or push confirmation is automatic.

## What the file contains

- One UTF-8 JSON document with a versioned manifest, row counts, streamed records and a SHA-256 checksum. Stored values use PostgreSQL's lossless text representation with their column types in the manifest; database NULL is JSON `null`. Preserve the original formatting when transferring the file.
- Main-record IDs, audit fields, XML IDs and both owned store-assignment tables are included. Foreign records are **not** copied. A reference with a source XML ID requires the same XML ID on the destination (the first in module/name order if several exist). Otherwise, users match by login, stores and cost centers by code, and employees by `accid`. A business key must identify exactly one record on each side. Other references, including POS roles, require a shared Odoo XML ID. For a missing identifier, configure matching records and identifiers before exporting again; numeric IDs alone are never accepted.
- Non-stored computed fields are not exported. Unsupported field types, dependent child fields, attachments, unreviewed relation tables, and incompatible schemas stop the migration. To migrate a different model, first review its ownership, references, side effects, and sequences and extend the supported-model definitions.
- Any occupied selected main or relation table blocks the **entire** push. To move only the other model, create a new pull selecting only that model. Validation requires temporary database space for the staged records and indexes; application constraints implemented only in Odoo Python are not run by a raw table copy.
