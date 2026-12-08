# Central sales stock receiver

This `ab_sales` build depends on canonical `ab_inventory`, not on
`ab_central_sync`. It owns `ab_sales_sync_request`. A fresh installation does
not import or rename rows in a previously deployed gateway database.

Set **Receive branch sales**, **Sales API User**, the exact existing
**Sales Branch Database UUID**, and **Allowed Sales Stores** on the replica.
Use a standard Odoo key over HTTPS on a dedicated API user. Give **Sales
Stock API Reader** for lookup only or **Sales Stock API Poster** for the
stock workflow. Neither API role grants direct ledger writes. Branch actions
write only after validating the replica, store and request; regular Odoo
permissions govern Central users' inventory actions.

The JSON-2 methods on `ab_sales_sync_request` are `stock_status`,
`stock_batches`, `store_totals`, `post_sale_stock`, `post_return_stock`,
and `post_stock_state`. Requests are checked against the enrolled replica,
the authenticated user, store, company, units and stock sources.

The optional purchase receipt methods require the installed Purchase addon.
They confirm already-released purchase movements for the authorized store;
they do not grant generic Purchase or Accounting write access, create a
second purchase, or post the accounting entry. They intentionally do not handle the
retired `ab_central_sync_native` purchase protocol.

An acknowledgment means new sale/return movements were actually posted.
Retries return the stored result. Cashier events update received-document
status without posting stock or replacing an actual cashier/accounting
journal. The separate transfer addon still needs its own integration.

In Central-owned stores, a sale can use the catalog price against the
highest-priced sellable batch when the catalog price is strictly higher.
Central validates this against the store's saved stock and catalog, keeps
the billed price on the invoice, and posts the selected batch movement.
Deploy the updated Central receiver before enabling catalog-price sales on Branch.

## Branch-owned stock pilot

For a cutover, reconcile the Branch and Central balances batch by batch and
pause stock activity while changing authority. An administrator uses
`ab_sales_sync_request._grant_local_stock_owner(store, replica)` in an Odoo
shell to designate the one permitted replica. Remove this store from other
active Sales replicas before granting ownership. The Branch activation matches
its saved balance fingerprint to Central before activating an epoch.
Do not grant the same store to a replacement replica or edit its sequence to
force a retry.

Once active, Central mirrors Sales movements in strict Branch event order.
It checks the store, replica, epoch, released batch, and physical conversion;
the Branch is responsible for availability and the price at checkout.
Central still controls purchase release and transfer confirmation. Central
reports can lag until the Branch queue catches up.
