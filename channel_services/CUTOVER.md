# Installation, ownership transfer and rollback

Use README.md for package building, protected configuration and guided installation.
Each channel runs one supervised process and owns one local SQLite queue. Odoo
continues to use PostgreSQL. Disk encryption is optional; retain
`encrypted_storage_confirmed=false` when storage is not encrypted.

## Prepare the target

1. Verify release checksums and matching Odoo addon versions. Record the existing
   service owners, account codes, provider identities, source UUIDs and branch/company
   mappings privately. Preserve existing activation flags and uncertain outcomes.
2. Provision the dedicated service users, shared read-only release and environment,
   private configuration directories (0700) and credential files (0600). Use trusted
   HTTPS for remote Odoo, branch RPC and provider connections. Configure appropriate
   storage capacity, off-host backups and operator alert delivery.
3. Install with `install.py install` as described in README.md. Installation alone
   does not start services, initialize queues or enable sending. Check ports and
   actual process ownership; do not rename or stop unrelated Odoo services.
4. Validate restoration of the matching Odoo database/filestore and queues in an
   isolated environment with external sending disabled. Evaluate representative
   load before making capacity guarantees; component checks are not a soak test.

## Transfer existing queues

1. Stop and verify all legacy receivers, pollers and workers owning the source
   queue before the final export. Keep rollback snapshots and the original database.
   The export's `--quiesced` flag is an operator assertion, not a process detector.
2. Export, partition, initialize and import using the commands in README.md.
   The partition manifest must assign every account and authentication source.
   Verify all table counts and row digests before activation. Preserve audit links,
   offsets, UUIDs, receipts, authorization markers and uncertain send outcomes.
3. Transfer ownership sequentially: fastecommerce, fastelegram, then fastwhatsapp.
   Start `crm-channel@CHANNEL.service` only after its old owners have stopped.
   Activate its `crm-channel-backup@CHANNEL.timer` and
   `crm-channel-monitor@CHANNEL.timer`. Never run legacy and replacement owners
   for the same queue/account simultaneously.
4. Check `/health`, `/ready`, authenticated `/diagnostics`, account mappings,
   required loops, backup integrity and monitor status. Enable reception/sending
   through the existing reviewed Odoo controls. Verify provider acceptance and
   callback routing with explicitly authorized operations.
5. Keep uncertain sends in review. Backlog, stale polling, disk capacity and backup
   alerts require operator attention; monitoring must not trigger blind retries.

Use the shared `crm-channel@.service` templates in this delivery. Do not restore
legacy per-worker templates. Service commands are `api`, `ops`, `backup` and
`monitor`; separate receiver/worker processes are unsupported.

## Upgrade and rollback

`install.py upgrade --release PATH` preserves the active channel set, takes backups,
checks the release, switches the shared application and verifies readiness. Failed
application upgrades restore the previous application. Schema changes and unit
changes require explicit handling; inactive channels remain inactive.

Before new traffic is accepted, ownership may return to the unchanged original
queue after stopping the new owners. After new traffic, stop affected owners and
reconcile incoming identities, provider evidence, receipts and offsets into one
authoritative queue before returning ownership. Starting a stale queue can duplicate
external sends. Application rollback never restores or merges an older queue.

Keep source identities stable during domain or reverse-proxy changes. Active-active
SQLite and network-share queue files are unsupported. Local backup files alone do
not provide disaster recovery.
