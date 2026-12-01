# Shared channel transport 1.1.0 — supervised independent runtime

One Uvicorn process owns each independent channel queue and its delivery,
authentication and per-bot polling loops. SQLite writes are serialized in process;
an exclusive owner lock fences other owners and management mutations. WAL is
initialized before concurrency and checked on subsequent connections, with FULL
synchronization and a 5,000 ms busy timeout. Required-loop failure fails readiness
and requests shutdown; shutdown joins owned loops before releasing ownership.

Already-authorized authentication outcomes are retained durably in existing
outgoing records and reported after source recovery without automatic resending.
No OTP or provider template is stored in authorization markers. Existing account
identities, deduplication, activation controls and uncertain-send review remain.

Shared deployment templates retain separate users with one release/virtual
environment, online backups every 15 minutes, backup-age monitoring and explicit
schema/import operations. The installer supports protected adoption, readiness
checks, upgrades and application rollback. The runtime package now includes the
previously omitted delivery worker module. Legacy PostgreSQL support remains in
the existing gateway source and its independent regression path.

Component tests are separate from the still-required current-source browser,
crash/outage/restore and performance acceptance gates. No deployment or ownership
transfer is authorized by this source release.
