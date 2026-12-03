# Installation, ownership transfer and rollback


## Approved production topology

Recorded from the operator's deployment decision on 2026-12-01. Use this layout
for future production preparation unless the operator explicitly changes it.

| Host | Components |
|---|---|
| New production callcenter server | Odoo Callcenter, its PostgreSQL database, FastWhatsApp, FastTelegram and FastEcommerce |
| Separate ecommerce server/location | Ecommerce application and its database |

The production callcenter server will not be the current callcenter VPS. Install
all three FastAPI services alongside Callcenter on the new server. FastEcommerce
belongs on the callcenter server even though the ecommerce application is remote.
Each channel retains its own local SQLite queue; Odoo continues using PostgreSQL.

Callcenter can reach the channel APIs through loopback (default ports 5088, 5089
and 5090). FastEcommerce communicates with the remote ecommerce application through
authenticated HTTPS. This integration does not require exposing either server's
database port. Publish the required WhatsApp webhook through a trusted HTTPS
reverse proxy; keep channel diagnostics private.

### Configuration to prepare

- New host addresses, DNS names, trusted TLS certificates, proxy routes and
  firewall rules. Actual target addresses and sizing remain to be supplied and
  verified; do not reuse current VPS details as assumed production values.
- Python 3.12, pinned release dependencies, dedicated channel users, the shared
  read-only application environment and separate private local SQLite queues.
- Per-channel protected configuration: service identity, queue path, Callcenter
  URL/database, scoped Odoo API credentials, diagnostics token, existing account
  codes/provider identities, and explicit reception/sending flags.
- WhatsApp phone-number ID, provider token, signature secret, verification token,
  account Odoo key and webhook route. If OTP is used, configure authentication
  source UUIDs, source credentials, sender/account mappings and approved templates.
- Telegram bot identity/token and polling ownership, without a competing poller.
- Ecommerce source UUID, HTTPS URL/database, exchange token and dedicated source
  Odoo key, with connectivity verified between the two hosts.
- Production Odoo service startup without development flags or automatic module
  upgrades; database filtering, disabled database listing, proxy/live-update
  routing, scoped company/branch permissions and worker sizing validated under load.
- Monitoring and backups for both hosts, operator alert delivery, retention,
  recovery copies outside each host and an isolated restore drill. Back up the
  matching Odoo database and filestore as well as channel queues.

Disk encryption is optional by operator decision. Keep
`encrypted_storage_confirmed=false` on unencrypted storage. Private directories,
credential permissions, API authentication and TLS remain required.

### Migration findings versus target requirements

The current host's disk utilization, development startup and historical ecommerce
queue alerts describe the source environment, not the new production host. Check
the new host independently. If existing state is retained, reconcile pilot backlog
and uncertain sends, preserve identities and offsets, and perform the controlled
queue transfer below. Never blindly retry uncertain sends or start competing owners.

The target topology is agreed; target capacity, end-to-end connectivity, recovery
and representative production load acceptance have not yet been verified. This
record does not authorize or claim a completed deployment.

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
