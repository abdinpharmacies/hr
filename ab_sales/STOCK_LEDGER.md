# Central sales stock receiver

This `ab_sales` build depends on canonical `ab_inventory`, not on
`ab_central_sync`. It owns `ab_sales_sync_request`. A fresh installation does
not import or rename rows in a previously deployed gateway database.

Set **Receive branch sales**, **Sales API User**, the exact existing
**Sales Branch Database UUID**, and **Allowed Sales Stores** on the replica.
Set the inventory store assignments on the dedicated API user. Use a
standard Odoo key over HTTPS. Give **Sales Stock API Reader** for lookup
only or **Sales Stock API Poster** for the stock workflow. Direct ledger
CRUD remains prohibited for these API users.

The JSON-2 methods on `ab_sales_sync_request` are `stock_status`,
`stock_batches`, `store_totals`, `post_sale_stock`, `post_return_stock`,
and `post_stock_state`. Requests are checked against the enrolled replica,
the authenticated user, store, company, units and stock sources.

The optional purchase receipt methods require the installed Purchase addon
and the API user's existing purchase/accounting access. They confirm
already-released purchase movements; they do not create a second purchase
or post the accounting entry. They intentionally do not handle the
retired `ab_central_sync_native` purchase protocol.

An acknowledgment means new sale/return movements were actually posted.
Retries return the stored result. Cashier events update received-document
status without posting stock or replacing an actual cashier/accounting
journal. The separate transfer addon still needs its own integration.
