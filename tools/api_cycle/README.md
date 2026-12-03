# Branch API verification tools

Branch19 owns ab_branch_gateway and its JSON-2 connector/replication changes.
Migrate19 owns the API receiver in ab_central_sync. Client sources are not copied
from the Migrate19 addon tree.

Run verify_branch.py through Odoo shell with a disposable codex_api_ branch
database and the private /tmp/api-cycle-work/connection.json test fixture.
It commits test records and changes test connection settings, including the
branch UUID. Do not run it unchanged on an existing working database. Manual
UI/API testing can use the current local databases with their original identities.

The fixture sets the disposable process db_serial to the Central fixture serial;
normal branches use their existing configured serial. Central fixtures generate
one standard inventory API key for both test branches, without manual branch-key
bindings. The HTTP checks cover automatic identification and RPC bypass denial.

The Central-side fixtures and HTTP tests remain in Migrate19/tools/api_cycle.
Migrate19/tools/api_cycle/build_release.py packages each role directly from its
own worktree. apply_release.py can prepare and apply an explicitly reviewed
Branch19 source package; it validates paths/hashes and backs up replaced files.

Run verify_view_sources.py with the Odoo virtual-environment Python to exercise
Odoo's actual file-backed view reader. It requires no database and checks the
gateway architectures used in XML developer mode. Also validate upgrades with
--dev=xml, not only standard mode.

Run verify_parameter_encryption.py through Odoo shell on a disposable codex_api_
database. It rolls back fixtures and tests the System Parameters server action,
selected-key validation, encryption idempotency, atomic rejection, administrator
access and the remaining connection controls in Settings.

Shared connection verification: run verify_shared_connection.py through Odoo shell
on a codex_api_ database. It rolls back fixtures and verifies canonical inventory
parameters, ignored old values, destination identity, stock-readiness invalidation
and policy refresh through the existing Connect action. Encryption tests also
verify removal of the obsolete Settings tab, fields and XML ID on upgrade.
