# ab_branch_sync

The branch POS and sales API use the selected store’s downloaded central stock and reserve sold quantities locally. After the first full download, sales, returns, payments and refunds continue during a central outage and synchronize on reconnection.

Match the replica serial and its **Allowed Sales Stores** on both databases. Set the central URL, database and Inventory Writer API key in the branch system parameters `ab_central_branch_connection.url`, `ab_central_branch_connection.database` and `ab_central_branch_connection.api_key`. The first stock request or checkout establishes the connection.

See the [workflow](workflow.md) for replica-specific keys, employee permissions, delivery retries and existing snapshot installations.
