# ab_branch_sync

The branch POS and sales API read live stock from central and submit sales and returns for the selected replica store.

Match the replica serial and its **Allowed Sales Stores** on both databases. Set the central URL, database and Inventory Writer API key in the branch system parameters `ab_central_branch_connection.url`, `ab_central_branch_connection.database` and `ab_central_branch_connection.api_key`. The first stock request or checkout establishes the connection.

See the [workflow](workflow.md) for replica-specific keys, employee permissions, delivery retries and existing snapshot installations.
