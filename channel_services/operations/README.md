# Production recovery operations

The crm19 job runs daily around 03:30 Cairo. PostgreSQL uses pgBackRest: full on
Sunday (and for the first backup), differential on other days. Retain four full
and seven differential backups plus their required WAL in
`/var/backups/crm19-postgresql`. Physical backups contain the PostgreSQL 16 main
cluster, including demo and rehearsal databases; attachment recovery is for crm19.

Matching application recovery sets remain in `/var/backups/crm19-daily` and
contain the filestore, fresh verified channel queues, protected configuration,
addon source, runtime wheels and SHA-256 manifests. `snapshot.json` identifies
the required pgBackRest backup label. These sets require the PostgreSQL repository;
they are not standalone database dumps. The superseded standalone scheduled dump
was removed after the first full and differential sets passed verification. The
existing daily timer now runs this job; there is no second legacy backup schedule.

`postgresql_snapshot.py` holds a SHARE lock on crm19 attachment metadata while
pgBackRest and filestore capture run. Odoo remains online, but attachment writes
may briefly wait. A five-second lock-acquisition timeout aborts a busy backup;
missing files or checksum mismatches also fail rather than publish an incomplete
set. Each channel queue is individually consistent and timestamped, not atomic
with PostgreSQL. Filesets are removed only when their pgBackRest backup expires.
Deployment/pre-change archives are untouched.

Install both Python scripts under `/usr/local/lib/crm19-operations/` and the
service/timer under `/etc/systemd/system/`. Configure pgBackRest from
`pgbackrest.conf`; PostgreSQL's `conf.d` uses `postgresql-archive.conf`. Enabling
archive_mode requires one PostgreSQL restart. Run stanza-create and check, then
complete the first full backup before relying on differentials. The repository
belongs to postgres with mode 0700; application recovery files are root-private.

Restore into an isolated PostgreSQL 16 environment using the label from
`snapshot.json` and `--type=immediate`, then restore its matching crm19 filestore.
Recover only to the selected backup's consistency point for that attachment set;
later PITR requires corresponding later attachment data. Stop external activity
and reconcile current provider receipts before restoring any channel queue.
Never restore over a running production cluster.

The operator selected same-server recovery storage. Delivered operator alerts
remain unconfigured. WAL archive failure requires prompt attention because WAL
accumulates on the database volume. Inspect pg_stat_archiver, pgBackRest info,
backup service results and filesystem capacity. The daily service fails visibly
if the database backup or channel/attachment verification fails.

References: https://pgbackrest.org/user-guide.html and
https://www.postgresql.org/docs/16/continuous-archiving.html.

## Local CRM merge rehearsal

`recover_crm.py` compares a pre-uninstall CRM restore with an isolated current
database. Run it only after restoring the source database and matching filestore,
with outbound channel traffic disabled. Both databases must use the same Odoo
source and installed CRM addons. The target database name must start with
`crm_recovery_` unless the explicit production target mode is selected. The
utility rejects unavailable models, missing service users,
unmapped relations, ambiguous identities, conflicting stable identities or
routes, enabled target accounts, and missing or corrupt attachment data. It
preserves current record edits and does not change database schema or security.

```bash
/opt/odoo19/venv19/bin/python channel_services/operations/recover_crm.py \
  --config /path/to/isolated-odoo.conf \
  --service-config-archive /path/to/configuration.tar.gz \
  --source-db crm_before_uninstall \
  --target-db crm_recovery_current
```

Review the JSON inventory before applying the merge with the same command plus
`--apply`. A successful apply commits one ORM transaction. Existing records are
preserved, imported records receive recovery XML IDs for safe reruns, newly
restored accounts have receiving and sending disabled, and their connection
status is reset to untested. Account provider identities and connection keys
are checked against the protected service configuration without printing
credentials. Verify model counts, attachment digests, saved replies, read
positions, account mappings, and chatter summaries in the isolated target
before preparing a separate production deployment. Restore protected service
configuration only inside the isolated environment; keep credentials out of
command output and rehearsal reports. If a bridge addon installation or service
user group repair is needed, obtain the repository's explicit `carrot`
authorization first.
Provider edit payloads that reference media require a separate explicit mapping;
the utility stops if it finds them. The 2026-12-13 source had none.

The completed 2026-12-14 local rehearsal is recorded in
`CRM_RECOVERY_VALIDATION.md`.

For the separately authorized production rollout, use `--production-target`
with source `crm_recovery_source` and target `crm19` exactly. Run the inventory
without `--apply` first and verify a current production backup, matching source
filestore, account identities, service-user access, and disabled target traffic.
The production mode refuses any other source or target database name. Add
`--apply` only after the inventory is accepted; rerun it before enabling the
accounts to confirm that no records are created twice. The production outcome
is recorded in `CRM_RECOVERY_VALIDATION.md`.
