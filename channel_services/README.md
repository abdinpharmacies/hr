# Independent channel services

This delivery contains runtime source and installation tools. QA harnesses, test addons and automated test trees are maintained outside the production checkout.

These source preparations implement the independent SQLite transport architecture.
They do not certify production readiness. See [the current release](RELEASE.md). Check [historical validation](VALIDATION.md) and the
[cutover checklist](CUTOVER.md) before deployment.

For future deployment, follow the [approved production topology](CUTOVER.md#approved-production-topology): a new Callcenter host with all three FastAPI services, and a separate ecommerce host.

## Packages and identity

`channel-transport` 1.1.6 is built from the maintained gateway source in
`../crm_messaging_gateway/app`. It reuses the durable SQLite lifecycle, deduplication,
ordering, media, uncertain-send review, authentication and website v1-v4 exchanges.
The legacy PostgreSQL implementation is lazy-loaded only by legacy deployments and
is excluded from the new runtime wheels and dependency lock. Each separately
versioned adapter wheel provides its own service entry point:

| Package | Provider | State | Private API port |
|---|---|---|---|
| fastwhatsapp | WhatsApp and website authentication transport | /var/lib/fastwhatsapp/queue.db | 5088 |
| fastelegram | Telegram polling and delivery | /var/lib/fastelegram/queue.db | 5089 |
| fastecommerce | Website exchange | /var/lib/fastecommerce/queue.db | 5090 |

The adapter entry points restrict service configuration to their provider and
SQLite. Every provider credential comes from protected configuration; startup
makes no Odoo credential-fetch request. Existing Odoo addon/model names, source
UUIDs, codes, submission tokens and provider identities stay unchanged.

`channel_schema` version 1 binds a queue to its service. `channel_account` maps
stable codes to provider identities, including `auth:<source UUID>` to its WhatsApp
account. Changes require explicit `ops migrate`; existing identities cannot be
reassigned or removed. Retain disabled accounts for history. The existing version-1
queue schema retains Telegram offsets, receipts and linked audits. Future adapters
must add versioned adapter migrations rather than modify historical identities.
The common library initially retains existing provider implementations; adapter
entry points supply the configuration and execution boundary.

## Build and install into staging

From the checkout root:

```sh
python3 channel_services/build.py --output /tmp/channel-release-20261129
```

The output contains four wheels, four source archives, six versioned Odoo addon archives (Messaging, Sales Workspace, Website, Telegram, WhatsApp Workspace and Abdin Sales), a SQLite-only dependency lock and SHA-256 release
manifest, deployment templates, runbooks and a source provenance record. Build input is an explicit runtime allowlist: tests, database files,
protected configuration, logs, workstation service scripts and PostgreSQL drivers
are excluded. Preserve the source commit and working-diff digest in release evidence;
this checkout already contained unrelated uncommitted work before implementation.
Use matching shared-library and adapter wheel versions from that release. Build
future versions together, then deploy each channel independently.

For each channel, create the dedicated system account using `deploy/sysusers.conf`,
one shared read-only Python 3.12 environment under `/opt/crm-channels/venv`, and
a release location `/opt/crm-channels/current`. Install the dependency lock and the two matching
wheels into that environment. For example, on the reviewed staging host:

```sh
/opt/crm-channels/venv/bin/pip install -r /private/release/requirements.lock
/opt/crm-channels/venv/bin/pip install --no-deps /private/release/channel_transport-1.1.6-py3-none-any.whl /private/release/fastelegram-1.0.6-py3-none-any.whl
```

Create `/etc/<service>` and `/var/lib/<service>` with mode 0700 and service ownership;
protect JSON files with 0600. Use the example as a schema, preserving the actual
existing account codes and identities. Replace placeholders privately. Disk encryption is optional. Keep `encrypted_storage_confirmed` false on
unencrypted storage; the field is retained for configuration compatibility and
does not grant access or bypass other checks. Use
local same-host persistent storage with WAL; network shares and active-active
SQLite are unsupported. Give each channel a separate volume/quota to contain disk
exhaustion; separate files on one full filesystem do not provide disk isolation.
Monitor volume free space and quota limits as well as the supplied checks.

Use one active channel per provider. Configure its service URL and diagnostics key
once on the channel. Keep separate messaging accounts for each bot, phone number or
storefront. Each account keeps its own provider identity and intake and sending controls.
FastEcommerce checks both endpoints before fetching media. Stores without media support
continue to exchange orders, lifecycle updates and text chats.

For a new FastTelegram installation, the guided installer accepts the Odoo connection
and creates an empty account registry. Configure the local service URL and diagnostics
key once in **Messaging Accounts → Advanced Telegram Settings**. The Telegram
account uses its mapped Messaging Service user. The connection dialog asks for
only the BotFather token. FastTelegram validates `getMe`, derives `tg_<bot_id>`, and
saves the token in its mode-0600 configuration. An existing bot ID reuses its code.
The FastTelegram systemd instance has a narrow write exception for its own
`/etc/fastelegram` directory so pairing can save that configuration atomically.
The dialog reports bot identity, FastAPI readiness, and FastAPI-to-Odoo authorization
separately. Only after all checks pass can the administrator enable Odoo intake and
start polling. Polling preserves pending provider updates and existing queue offsets.
Outgoing sending remains separately disabled until explicitly configured.

FastWhatsApp also needs `/etc/fastwhatsapp/auth.json`. Start from the disabled,
empty example and supply the verified existing source/account/template inventory.
Ecommerce keeps OTP creation, expiry, validation and replay protection. Callbacks
and OTP transport remain inside FastWhatsApp. Migrate any existing WhatsApp
credentials from Odoo System Parameters through private host administration before
starting a receiver. FastTelegram pairing writes its token directly to protected
service configuration; do not keep the old Odoo token-fetch startup dependency.

Run explicit initialization as the channel user:

```sh
/opt/crm-channels/venv/bin/python -m fastelegram ops migrate
/opt/crm-channels/venv/bin/python -m fastelegram ops status
```

Use `CRM_MESSAGING_CONFIG` and, for WhatsApp, `CRM_AUTH_CONFIG` to select alternate
private staging paths. Initialization registers identities and checks queue scope.
All normal entry points require the matching registry before starting.

## Guided installation and connection

Build a release with `python3 channel_services/build.py --output /private/release`.
On the separately authorized target host, run its `install.py` as root:

```sh
python3 /private/release/install.py install --channel fastelegram --release /private/release
python3 /private/release/install.py check
```

The wizard requests the existing account identity, provider credential, scoped
Odoo API key and database, plus the ecommerce connection for website service.
For adoption, supply `--adopt-config /private/existing.json`; WhatsApp can also use
`--adopt-auth /private/auth.json`. These files must be private. Keep all existing
identities and credentials; move durable state through the partition/import process
below. Installation creates protected configuration and dedicated users but does
not initialize the schema, start services or enable reception/sending.

In Odoo, an administrator opens the messaging account, confirms its company,
branch and service user, then selects **Service-to-Odoo Key**. **Create Additional
Key** adds an expiring key for that same scoped user and preserves existing keys.
Copy it to the installer's protected configuration. Enter the service URL and its
separate diagnostics connection key in **Service Connection**, then use **Test
Connection**. This checks channel identity, account mapping and required loops.
The key stays masked; connection testing never changes activation flags. Both
English and Arabic strings are provided. Service APIs bind loopback; a remote
Odoo connection needs a separately configured trusted HTTPS private proxy.

After explicit schema initialization and durable-state transfer, authorized
activation uses `crm-channel@CHANNEL.service` and the corresponding
`crm-channel-backup@CHANNEL.timer` and `crm-channel-monitor@CHANNEL.timer`.
Enable reception and sending only through the separately reviewed activation
controls; pairing is not activation.

```sh
python3 /private/release/install.py status
python3 /private/release/install.py upgrade --release /private/new-release
python3 /private/release/install.py rollback
```

Upgrade backs up active channels, stops only managed active instances, switches
one shared release, restarts that same set and checks identity/readiness. A failed
candidate restores the previous application. Schema changes are never automatic.
Inactive instances remain inactive. Template changes require a separate reviewed
unit installation; this command refuses to silently replace changed units.
Application rollback does not reconcile already-sent external operations or restore
an older queue. Preserve queue state and use the cutover reconciliation procedure.

## Services and monitoring

Templates under `deploy/` run as separate users and write only their own state.
They have no workstation paths or pilot certificates. Do not install or enable them
alongside legacy owners. Check port availability and service/source mapping first.
The supplied APIs bind loopback only, disable API documentation/access logging and
keep proxy headers disabled. Publish only the WhatsApp webhook prefix through the
reviewed production TLS reverse proxy. Telegram uses polling, and ecommerce uses
its dedicated HTTPS exchange worker, not the HTTP listener.

Commands are `api`, `ops`, `backup` and `monitor`. `api` owns one process lock
and starts delivery, authentication and per-bot polling threads under its lifecycle.
Blocking provider and Odoo requests run outside the API event loop. Required-loop
failure fails readiness and requests supervised process shutdown. Shutdown waits
for owned threads before releasing the lock. Separate worker/receiver commands
are rejected. The new release contains only `crm-channel@.service` and its shared
backup/monitor templates. Legacy per-worker templates are excluded from delivery.

SQLite WAL is initialized before loops start and verified on later connections.
Connections use FULL durability and a 5,000 ms busy timeout. A shared process lock
serializes write transactions across store instances; network calls occur outside
those transactions. Schema/import/review commands require the owner to be stopped.
Status and verified online backups can run while it is active.

Authentication authorization markers and outcomes reuse the durable outgoing table.
OTP codes are never stored in those markers. Interrupted sends become uncertain;
accepted outcomes remain queued across Odoo outages and are reported without
resending. These changes require candidate acceptance before deployment.

`/health` reports process liveness. `/ready` checks the durable schema and required-loop health. `/diagnostics`
requires the protected diagnostics Bearer token and returns sanitized queue counts,
backlog age, polling health, review count and disk availability. It never returns
message bodies or provider tokens. Restrict all three paths at the public proxy.
`ops status` retains the detailed existing local metrics.

Per-channel monitor timers run every minute and fail their service for queue
unavailability, <1 GiB free space, >120-second backlog, stale Telegram heartbeat or
uncertain sends, unavailable required loops or missing/stale verified backups. Wire failed monitor units into the host's existing alerting system
before acceptance. Monitoring does not automatically retry ambiguous sends.
Fifteen-minute backup timers use APSW's supported online backup and integrity check,
including registry tables. Copies remain mode 0600 under the private channel state
`backups/` directory. Configure encrypted off-host retention and capacity monitoring;
local backups alone are not disaster recovery. Do not copy a live WAL database
file with ordinary filesystem copy.

## Queue partition and isolated restore

Stop old owners before the final export. `--quiesced` is an operator assertion,
not an automatic process detector. Use the legacy environment with PostgreSQL
drivers only for export; the new runtimes never connect to PostgreSQL:

```sh
CRM_MESSAGING_CONFIG=/private/legacy.json /legacy/venv/bin/python -m app.ops export --file /private/cutover/queue.jsonl --quiesced
PYTHONPATH=crm_messaging_gateway /legacy/venv/bin/python -m app.channel_partition --source /private/cutover/queue.jsonl --manifest /private/cutover/partition.json --destination /private/cutover/partitioned --quiesced
```

Create the parent directory with mode 0700. The manifest explicitly assigns every
account to one service and every authentication UUID to a WhatsApp account. Polling
offsets are assigned by Telegram provider identity; audits follow incoming event
IDs. Duplicate JSON keys, duplicate provider assignments, unknown records, missing
audit parents and digest discrepancies abort before publishing any partition.
All queue row values are preserved, including IDs, UUIDs, fingerprints, attempts,
receipts, offsets, timestamps and ambiguous outcomes. `verification.json` records
the source and per-channel table counts/digests. These are integrity checks, not
cryptographic signatures; protect the export against unauthorized modification.

Initialize the target queue/registry, then import its assigned file with services
stopped and all send flags disabled:

```sh
/opt/crm-channels/venv/bin/python -m fastelegram ops import --file /private/cutover/partitioned/fastelegram.jsonl
/opt/crm-channels/venv/bin/python -m fastelegram ops status
/opt/crm-channels/venv/bin/python -m fastelegram backup
```

Import requires empty lifecycle tables. Counts, row digests and foreign keys are
verified in one transaction, and an import containing another account or polling
identity rolls back. The pre-registered channel identity is retained. Back up
matching Odoo databases/filestores, source and protected config separately under
private encrypted administration. Do not include credentials in release archives.

To prove restore, stop only isolated staging owners, restore each online snapshot
to a new private state directory, and point a private configuration at it. Keep
sending, auth and all account enable flags off; run `ops status`, verify matching
counts/digests/offsets and inspect representative Odoo attachments/history. Never
start a cloned queue's poller or sender against real provider credentials.

Use `install.py status --channel fastelegram` to check Telegram independently.
Upgrade Odoo Messaging and Sales Chatter before installing transport 1.1.6.
Both controller and JSON-2 clients now call `telegram_status` with the selected
account code and bot ID. Each bot has its own polling loop and offset.
