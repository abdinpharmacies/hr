# API cycle verification and release

Run verify_gateway.py through Odoo shell on an isolated database whose name
starts with codex_api_. The script rolls back its fixtures. Use alternate ports,
workers=0 and max_cron_threads=0; do not run it against a business database.

build_release.py prepares /tmp/api-cycle-release/central and branch from the
authoritative dev-migrate19 Central source and Branch19 client source.
Central packages contain ab_central_sync. Branch packages copy ab_branch_gateway,
ab_branch_sync, ab_odoo_connect and ab_odoo_replication directly from Branch19.
No client addon or client overlay is stored in Migrate19. Generated
Python caches, demo directories and test packages are excluded from the release.
The output directory is regenerated on each invocation.

Test the exact release sources using Migrate19 as the Central addon base and
Branch19 as the branch addon base. Central changes already live in this workspace.
Branch19/tools/api_cycle/apply_release.py prepares and applies transfers only to
Branch19; it rejects stale plans targeting another role. Upgrade ab_central_sync
on Migrate19 first. Upgrade ab_odoo_connect and ab_odoo_replication and install
ab_branch_gateway on Branch19. Activate ar_001,
upgrade the affected modules and verify translated menus at runtime. Review and
configure branch credentials and scopes before enabling capture or replication.

Verification performed on 2026-12-01 uses disposable codex_api_ databases. The
checks cover Central-key authentication, branch spoof rejection, direct RPC
rejection, shared permission levels, row isolation, null masking, hidden-field
search rejection, concurrent duplicates, lost-response recovery, durable JSON
exports, local application before acknowledgment, key encryption, key revocation,
UOM conversion, accounting posting and atomic rollback of invalid journals.
Employee fingerprints and attendance are deferred by user instruction.

## Reproducing the checks

Use private configuration files outside the repository. Create isolated Central
and Branch19 databases with names starting with codex_api_. Install the affected
addons with targeted module operations, workers=0 and max_cron_threads=0. The
Central test server uses port 5069 and the branch test configuration uses 5079;
use gevent ports 5072 and 5082 respectively. Preserve occupied user ports.

1. Run verify_gateway.py through Odoo shell with the Central test configuration.
   Its fixtures are rolled back.
2. Run setup_http_fixture.py through Central Odoo shell. It commits test fixtures
   and writes /tmp/api-cycle-work/connection.json with mode 600. Keep this file
   private; it contains a test-only Central key.
3. Start Central HTTP with its dbfilter limited to the isolated test database.
   Run verify_http.py with the project virtual environment.
4. Run Branch19/tools/api_cycle/verify_branch.py through Odoo shell with the Branch19 test configuration.
   It commits test records, including offline delivery and accounting examples.
5. Export the current translation POT, validate both Arabic catalogs with
   msgfmt --check-format, upgrade the affected test modules, and verify an Arabic
   menu differs from its English value at runtime.
6. Build the release from the owning worktrees. The Branch19 transfer helper is
   optional when the source is already there. It checks hashes before writing,
   backs up existing files and verifies applied hashes; it does not transfer
   client source from Migrate19.

Manual UI/API checks may use the current local development databases. Preserve
their UUIDs, replica identities and connection settings. The fixture scripts
above are intentionally restricted to disposable databases because they commit
fixtures and replace test credentials/authorization settings.

See [implementation status](STATUS.md) for applied sources, verification results
and the remaining activation and business-data checks.

## Branch connection controls regression

Run verify_connection_ui.py through Central Odoo shell after a targeted
ab_central_sync upgrade and the isolated HTTP fixture setup. It checks removal
of all branch-key setup screens and fields, automatic serial/UUID registration,
one standard Central key for two branches, shared policies with row isolation,
branch deactivation, Central key revocation and runtime Arabic labels. Its fixtures
roll back. Model permissions remain global in Shared API Models.

## Purchase, stock, sale and return regression

Run verify_business_cycle.py through Central Odoo shell on a disposable
codex_api_ database with ab_central_sync, ab_purchase and ab_purchase_ob
installed. Its dependencies include native sales and employee POS access.
Use the same isolated-port and disabled-cron settings described above.

The script prepares synthetic master records and a staged native store. It
posts an opening, rejects a purchase without accounting authorization, submits
the authorized purchase, confirms its physical receipt twice, approves a
fractional sale twice, settles its payment twice, returns part of the sale,
settles its refund twice, and submits a supplier credit notice. It checks
purchase and credit journals, preserves the second store, and reconciles the
closing stock to 11 boxes. All business fixtures and temporary accounting
authorization changes roll back. This exercises Central business methods;
verify_http.py and Branch19's verify_branch.py cover transport and delivery.
