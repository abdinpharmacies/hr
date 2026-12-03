# Production recovery operations

`backup_odoo.py` is specific to the existing crm19 topology. Run it as root with
Odoo's Python environment. It delegates database and attachment access to the
existing `odoo19` account and does not stop application or channel services.

A repeatable-read PostgreSQL snapshot supplies both the custom-format database
dump and the attachment file list. Every referenced attachment is checked against
its stored checksum, then checked again in the completed archive. Missing or
changed files fail the backup. Failed `.partial-*` directories are retained for
investigation and never counted as completed recovery sets.

Completed root-private sets include the database, matching attachment archive,
fresh verified channel queue snapshots, protected configurations, addon source,
channel wheels/templates, exact source
revisions and SHA-256 manifest. Keep core source at the recorded revision when
restoring. Seven daily and four weekly sets are retained only within
`/var/backups/crm19-daily`; deployment and pre-change archives are not pruned.

Install the script under `/usr/local/lib/crm19-operations/`, and install the
service/timer under `/etc/systemd/system/`. The timer runs daily at 03:30 Cairo
with up to five minutes of jitter. Start the service once and inspect its result
before enabling the timer. Backup files contain production data and credentials;
they are not encrypted off-host copies.

The operator selected same-server recovery storage. Delivered operator alerts
remain unconfigured. Queue snapshots are individually consistent and timestamped;
they are not atomic with the Odoo database snapshot. Restore into an
isolated environment before replacing production; stop external activity and
reconcile current provider outcomes before restoring messaging queues.
