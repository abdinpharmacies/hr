# Connect a branch to central inventory

Install `ab_central_sync` on central and `ab_branch_sync` on the branch.

1. Match the active replica on both databases. The branch Odoo configuration's `db_serial` selects the replica. Its serial and **Allowed Sales Stores** must agree with central by store code. Give the central API account **Inventory Writer** and the intended inventory stores.
2. In the branch's **Settings → Technical → System Parameters**, set `ab_central_branch_connection.url`, `ab_central_branch_connection.database` and `ab_central_branch_connection.api_key`. Use the central address, central Odoo database name and the writer's API key.
3. Open the branch POS or submit through the normal branch sales API. The first stock request or checkout connects the store and enables new central purchases for it. Wait for the first complete stock download for the selected store, including after upgrading a live branch.

4. Sign in with a sales employee, look up an item and submit a bill. Settle the locally approved bill at the cashier. Check the store balance before and after the sale in the same selling unit.
5. During a central outage, continue sales and eligible returns on the branch. It queues payments and refunds and reserves sold stock. After reconnection, the branch delivers queued events and refreshes its stock. Retries use the same transaction identifiers.

Central authenticates an active **Inventory Writer** using an Odoo API key. The replica's **Allowed Sales Stores** and the writer's Inventory Stores determine which stores can be used. Keep the existing POS employee profiles on both sides.

An ordinary key requires an explicit Inventory Stores assignment overlapping the selected replica or a unique designated API user assignment for purchases or transfers. An unassigned writer cannot discover a replica by company. If the writer serves several replicas, issue a separate key for each in Odoo's **Preferences → Account Security**. Enter `replica:<db_serial>` as the key description, for example `replica:29` for replica serial 29. Use the replica serial even when its store code differs. Issue the key as a central Inventory Writer with Settings access or existing authority for the replica's full sales-store list. The generated key authenticates only that replica's inventory endpoints. Revoking it or removing Inventory Writer access stops synchronization.

The [workflow](workflow.md) covers purchase receipts, retries and previously activated snapshot stores.
## Branch POS stock lookup

`sales_stock` uses the Central Inventory Writer role and the active replica selected by the branch config's `db_serial`. Assign its sale-enabled stores on the replica only. For example, replica `78` can authorize store code `1` regardless of the writer's own Inventory Stores or purchase assignment. The assignment requirements below apply to other operations.
