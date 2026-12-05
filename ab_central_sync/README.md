Install `ab_central_sync` for the inventory-only central API. See the
[current installation and protocol notes](workflow.md#inventory-only-central-installations).
The historical native POS setup below requires `ab_central_sync_native`.

## Current separate Model API — 2026-12-03

Model operations now use /ab_central_sync/v4/models/<action>, sharing the existing
connection and security helpers. Masters are queued before Central save and
appear/change locally only through enabled replication. Inventory routes and
business files remain unchanged. Model policy refresh and recovery are separate
from Inventory connection/retry. See Central ab_central_sync/API_SETUP.md for
current operation flows, compatibility, model job configuration and recovery.
Earlier local-first master descriptions below are historical. Accounting drafts
continue posting only on Central; stock and cashier ownership remain unchanged.

# ab_central_sync

<<<<<<< Updated upstream
Central receives authenticated branch sales and returns and posts their inventory movements against the store assigned to the replica.

Follow the [branch connection guide](guide.md) to start selling. The [workflow](workflow.md) covers stock ownership, receipts and recovery.
=======
Version 19.0.7.0.0. Central inventory receiver authenticated by Inventory Writer user API keys.

See [workflow.md](workflow.md) for setup, unit mapping, inventory ownership, POS behavior and recovery.

See [Branch and Central API cycle](API_CYCLE.md) for the target shared model
permissions, request lifecycle, replication acknowledgment and staged delivery
plan. See the setup guide to activate the implemented model gateway.

The runtime model gateway and branch extension are documented in [API setup](API_SETUP.md).

Inventory and model requests use the same Central-issued API key. Branches send
their configured serial and database UUID without per-branch key setup. Model and
field permissions remain shared across every branch in Shared API Models.

Shared API Models provides a searchable Model Name picker displaying business
names and technical identifiers. Readable Fields and Writable Fields are
filtered to the selected model and existing API security rules. Switching models
clears previous field selections and Assigned Records. Existing policies keep
their technical identifiers and permissions.
>>>>>>> Stashed changes
