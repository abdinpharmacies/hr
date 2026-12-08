# CRM WhatsApp isolation migration

`ab_crm_whatsapp` already depends only on CRM messaging. Version `19.0.3.0.0` of
`ab_crm_whatsapp_workspace` also removes its legacy API dependency and owns separate
history, channel profiles, templates and private service helpers. There is no old
dashboard import, webhook inheritance, public legacy service API, or fallback
sending path. The gateway and durable queue remain the messaging entry points.

Fresh installations need no migration and do not install `ab_whatsapp_api`.
Existing installations require this migration **before restarting/upgrading with
the new code**. A normal module upgrade alone cannot copy the old CRM history.

## Existing installation procedure

1. Stop the application and all workers/writers for the target database. Save
   unsent browser drafts. Keep the stopped service in maintenance until verified.
2. Take a restorable database and matching filestore backup on the deployment
   host, and retain the previous addon source for rollback. Rehearse the upgrade
   on an isolated copy with cron/provider activity disabled.
3. Use the Odoo Python environment and a private config whose `db_name` exactly
   names the target. Inspect the dry-run report, then apply. The helper refuses
   active database sessions, unexpected schema/foreign keys and conflicting state.
4. Upgrade the workspace, verify it, then restart the application and refresh
   browser sessions. Do not uninstall the legacy addon as part of this operation.

```bash
python tools/crm_whatsapp_isolation/migrate.py --config "$CRM_CONFIG" --database "$CRM_DATABASE"
python tools/crm_whatsapp_isolation/migrate.py --config "$CRM_CONFIG" --database "$CRM_DATABASE" --apply
python /opt/odoo19/server/odoo-bin -c "$CRM_CONFIG" -d "$CRM_DATABASE" \
  -u ab_crm_whatsapp_workspace --http-port=5069 --gevent-port=5072 \
  --workers=0 --max-cron-threads=0 --no-http --stop-after-init
```

The copier preserves IDs and creates independently owned sequences. It copies
only CRM-linked history and the profiles referenced by that history. Templates
referenced by CRM accounts or CRM messages are copied; both template foreign keys
are moved to the CRM table. Legacy source rows remain in their original tables.
Odoo subsequently removes the obsolete CRM extension fields from legacy models;
the copied CRM history retains those values. Source records and the CRM copies
are independent thereafter. Legacy-only history is not automatically imported.

The copy is transactional. Repeating a completed migration reports
`already_migrated`. The copy and Odoo upgrade are separate transactions: if upgrade
fails, remain stopped and fix forward or restore the database/filestore and previous
source together. Never run old source against the migrated CRM template foreign keys.

The legacy addon, if independently installed, resumes its own unmodified API,
webhook and dashboard behavior. Configure its provider ownership independently;
CRM no longer patches or disables that addon. CRM still enforces its own queue
ownership, signed reception and provider activation controls.

## Validation

Validated on an isolated existing database and a fresh database with the legacy
addon uninstalled and its tables absent:

- Copy and targeted upgrade preserved identical fingerprints for 92 CRM history
  records, six profiles and one referenced template, with valid CRM links.
- Repeating the migration was safe; the missing-migration upgrade guard passed.
- `verify.py` passed on both databases: replay handling, immutable history,
  public/service/staff permissions, template payloads, outgoing history projection,
  and mocked template inventory refresh. Its synthetic changes roll back.
- All 33 existing workspace regression tests passed with zero failures/errors.
- English/Arabic model labels, both Arabic catalogs, XML and Python checks passed.

Run `verify.py` only on a disposable validation database:

```bash
python /opt/odoo19/server/odoo-bin shell -c "$CRM_CONFIG" -d "$CRM_DATABASE" \
  --http-port=5069 --gevent-port=5072 --workers=0 --max-cron-threads=0 --no-http \
  < tools/crm_whatsapp_isolation/verify.py
```

No real Meta sends or live template requests were used during validation.
The local `callcenter` database has the isolation migration marker and 92 CRM WhatsApp history records. Production has not received this migration.
