# Delivery validation — 2026-12-01

The source review and isolated regression run completed before removing the
development test trees: **395 passed, 31 skipped** for channel services and the
shared gateway, plus **1 passed** for the branch TLS regression. The skipped
checks require additional environment configuration; they are not passes.

Coverage includes queue partition/import, identity preservation, SQLite storage,
exclusive ownership, supervised loops, authentication outcomes, backup/restore,
installer rollback, installed adapters and release contents. The branch TLS check
verifies that failed certificate validation does not fall back to insecure HTTP.

Tests and private rehearsal data are archived separately from the production
checkout. The release builder excludes tests, caches, private configuration,
databases and legacy PostgreSQL drivers. See RELEASE.md for the delivered versions
and CUTOVER.md for installation and ownership transfer.

These component results do not establish production throughput. Earlier load and
soak failures remain unresolved acceptance evidence; extensive performance gates
were explicitly deferred. No live Odoo database upgrade, provider send or service
restart was performed for this delivery cleanup.
