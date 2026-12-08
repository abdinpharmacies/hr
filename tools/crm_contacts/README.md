# CRM contacts migration

Version 19.0.3.0.0 uses `ab_crm_contacts`: one person with multiple child channel
identities. `ab_crm_identity` remains the identity storage and enforcement model.
The Contacts form displays these identities; existing verified linking flows and
account access controls remain enforced. No automatic person deduplication or
identity reassignment occurs. Internal `customer_id` relation names and existing
action/view/menu XML IDs remain compatible. Direct integrations using the old
model name must switch to `ab_crm_contacts`.

## Deployment

1. Schedule maintenance, have staff save drafts, and stop every application,
   worker, integration and interactive database session writing to the target.
   Do not start the new code against the old schema.
2. Take a restorable database and matching filestore backup on the deployment
   host. Retain the old source revision for rollback. Rehearse restoration and
   this upgrade on an isolated copy with cron and provider accounts disabled.
3. Use a private Odoo config naming exactly the target database. Run the helper
   without `--apply` first. It rejects conflicting schemas, server actions using
   the old model, and unsupported many-to-many fields. Review custom integrations
   and automation separately; the helper does not rewrite arbitrary source code.
4. Apply the rename, then immediately run the coordinated targeted upgrade with
   the new source. Keep maintenance in place until verification passes.

```bash
python tools/crm_contacts/migrate.py --config "$CRM_CONFIG" --database "$CRM_DATABASE"
python tools/crm_contacts/migrate.py --config "$CRM_CONFIG" --database "$CRM_DATABASE" --apply
python /opt/odoo19/server/odoo-bin -c "$CRM_CONFIG" -d "$CRM_DATABASE" \
  -u ab_crm_core,ab_crm_messaging,ab_crm_sales_workspace \
  --http-port=5069 --gevent-port=5072 --workers=0 --max-cron-threads=0 \
  --no-http --stop-after-init
python /opt/odoo19/server/odoo-bin i18n import -c "$CRM_CONFIG" -d "$CRM_DATABASE" \
  -w -l ar_001 ab_crm_core/i18n/ar_001.po
python /opt/odoo19/server/odoo-bin shell -c "$CRM_CONFIG" -d "$CRM_DATABASE" \
  --http-port=5069 --gevent-port=5072 --workers=0 --max-cron-threads=0 \
  --no-http < tools/crm_contacts/verify.py
```

Use the deployment's Odoo Python environment. Check the alternate ports are free;
never stop a user's development server to free them. The scoped Arabic import refreshes retained labels from the previous model; repeat
for each installed Arabic locale with its matching catalog. The verifier expects the
full workspace and installed Arabic (`ar_001`) language.

The migration is transactional and checks contact and identity row fingerprints.
It preserves IDs, foreign keys, model/field metadata IDs and legacy XMLID aliases,
renames indexes/constraints/sequence, and updates supported model/reference
metadata. Repeating it after success reports `already_migrated`. An Odoo schema
guard blocks an upgrade that skipped the migration. The rename and Odoo upgrade
are separate transactions: if the upgrade fails, remain in maintenance and fix
forward or restore the backup and old source together. Do not run old code against
the renamed database. After verification, restart with the new source and have
users refresh their browser sessions.

## Validation evidence

See the module changelog entries for the isolated upgrade and regression results.
The local `callcenter` database has the contact migration marker and `ab_crm_contacts` table. Adding these files does not migrate production.
