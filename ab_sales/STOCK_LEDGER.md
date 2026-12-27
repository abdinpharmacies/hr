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

For store-balance displays, `store_totals_for_stock_readers` accepts only
`codes` (up to 200 product codes) from a user or API key with **Sales Stock API
Reader**. It returns aggregate sellable stock for all active stores, including
non-sales locations, without a replica, origin, selected store, or company
filter. It does not return batch records or accept inventory changes. Pending
and expired stock are excluded. A JSON `null` means an amount could not be
verified; a numeric zero is a verified zero. The existing Branch endpoints,
including `store_totals_all_branches`, retain their enrollment checks.

The optional purchase receipt methods require the installed Purchase addon.
They confirm already-released purchase movements for the authorized store;
they do not grant generic Purchase or Accounting write access, create a
second purchase, or post the accounting entry. They intentionally do not handle the
retired `ab_central_sync_native` purchase protocol.

An acknowledgment means new sale/return movements were actually posted.
Retries return the stored result. Cashier events update received-document
status without posting stock or replacing an actual cashier/accounting
journal. The separate transfer addon still needs its own integration.

## Independent document, inventory and cashier delivery

The `sync_branch_document` endpoint accepts a committed sales or return
header and all its lines, even with zero inventory movements. It does not
create stock. A return waits until the original invoice is settled by an
authorized cashier journal. The new path does not accept cancellations.

The `sync_branch_inventory` endpoint mirrors saved sales and return movements
from their authenticated replica after the parent Central documents exist.
Their identity is `(db_serial, res_id)`, where `res_id` is the original Branch
inventory row ID. The Central inventory header retains the business-line
link. `header_ref` is reporting metadata only. Identical retries acknowledge
the existing row; inconsistent movements are rejected without rewriting it.

New cashier journals link by Branch document identity and are the only
source of payment status for new synced documents. Existing purchase and
transfer workflows remain on their existing protocols. Review old requests
and cutover scope before deploying the Branch sender; do not replay history
against a cleared inventory ledger.
