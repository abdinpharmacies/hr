# Independent channel services release candidate — 2026-12-01

This release prepares three independent services, each with one FastAPI process,
supervised workers, a dedicated user and SQLite queue. The release and Python
environment are shared and read-only to service users. Activation remains explicit.

Versions: channel-transport 1.1.2; fastwhatsapp, fastelegram and fastecommerce 1.0.2;
Messaging 19.0.1.12.4; Sales Workspace 19.0.1.44.11; Website 19.0.1.18.9;
Telegram 19.0.1.2.1; WhatsApp Workspace 19.0.1.9.1; Abdin Sales 19.0.4.1.23.

Included corrections cover committed replies, scoped/coalesced inbox refresh,
worker idle scheduling, branch intake locks and administrator connection setup.
Durable ownership, recovery, readiness, backup and graceful shutdown remain intact.
Both Arabic catalogs and addon developer metadata are included. Runtime archives
exclude tests, caches and development migrations; archive versions come from the
addon manifests. Provenance records hashes of included source inputs, including
uncommitted files, alongside the commit and tracked diff digest.

The approved release preparation accepts recorded component/correctness evidence
where sources match and defers extensive load and soak gates. Historical failures
remain failures; this release does not claim capacity or production acceptance.
The bounded component validation is recorded in [VALIDATION.md](VALIDATION.md).

Delivery includes four wheels, four source distributions, six Odoo addon archives,
pinned runtime dependencies, installer, service templates, runbooks, provenance,
and an artifact checksum manifest. Verify every entry in `artifacts.json` before
installation. Existing Odoo dependency addons must already be supplied by the
matching Odoo installation; these six archives are not a complete Odoo server.

The callcenter cutover was activated on 2026-12-01 with separate SQLite queues
and the legacy queue preserved. A new target still requires explicit installation,
queue transfer and activation following CUTOVER.md. This source cleanup does not
redeploy services or certify the deferred performance gates.

The operator explicitly approved unencrypted queues on 2026-12-01. Transport
1.1.2 removes mandatory encryption confirmation; adapters 1.0.2 pin that transport.
Private directories, credential permissions, API authentication, TLS validation,
queue ownership and explicit activation remain unchanged. The earlier 1.1.1
bundle and its validation remain historical evidence.

Installer preparation also normalizes the credential-free shared release to
readable directories/files under a private administrator umask, while protected
configuration and queue directories remain private.

1.1.3 adds optional hashed webhook replay receipts for fresh-queue cutovers without importing message payloads. Adapters 1.0.3 pin that transport.
