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
