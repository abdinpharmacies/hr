# PostgreSQL table transfer

`odoo_table_migrate.py` transfers physical tables in the `public` schema between PostgreSQL databases. Despite its historical filename, it uses no Odoo libraries, registry, model definitions, or version checks. It requires Python 3.9+ and `psycopg2`. Use the same script version on both hosts.

```bash
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python ./odoo_table_migrate.py
```

1. **Pull:** enter the peer user, source database, space-separated physical table names, and output JSON file. Every physical column and row is streamed from one consistent snapshot. Values are encoded as PostgreSQL text with JSON `null` for SQL NULL. For example, a physical `status` column is exported even if an application no longer uses it.
2. Transfer the file privately. Keep it owner-readable only: it can contain employee PINs and other sensitive data. Old registry-based exports must be pulled again.
3. **Push:** enter the destination database, the same table names, and the transferred file. `validate` checks emptiness, file integrity, column conversions and insertion order using temporary tables. Only an actual insert exercises destination triggers, defaults, unique constraints and foreign keys.
4. With destination workers stopped and a backup available, choose `push` and type `PUSH <database>`. Every selected table must be empty. The script locks and rechecks them, inserts in foreign-key order, and advances owned PostgreSQL serial/identity sequences in the same transaction. A failure rolls back the import. Generated columns are recomputed by PostgreSQL.

Use table names such as `res_users`, not application names such as `res.users`. Include **relation tables explicitly**: e.g. add `ab_replica_db_store_rel` for replica store assignments and `ab_promo_program_store_rel` for promotion store assignments. Include all applicable scoping links: an empty store restriction can mean all stores.

Validate and push match writable columns by name. Source-only columns are reported and skipped; destination-only columns receive their defaults or NULL. A required destination-only column without a default, or a table with no shared writable columns, stops the import. Existing PostgreSQL transfer JSON files can be reused.

All IDs are copied literally. Referenced rows outside the selection must already represent the **same records under the same IDs** at the destination. PostgreSQL can reject a missing FK but cannot detect an ID belonging to a different employee, store, or company. The script does not remap IDs, transfer external files, or adjust application business-number sequences.

The script and its adjacent cache must be in a directory writable by the peer user. Separate pull/push defaults are saved in `.odoo_table_migrate.cache.json`; the cache holds only connection choices, table names, and the path. A local socket is used (`PGHOST` and `PGPORT` can select another local cluster).
