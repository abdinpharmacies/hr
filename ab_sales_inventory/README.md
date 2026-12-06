# Native sales inventory

This branch Odoo 19 addon connects the existing sales/POS/cashier screens to
central stock snapshots through `ab_branch_sync`. Each store has an explicit backend configuration; the default
continues to use the existing external sales backend. Native stores operate without a
SQL Server connection. Historical legacy invoices retain their original backend.

Administrators configure the backend before creating native documents. Operators
need the Native Sales role, assigned inventory stores and an authorized employee
session. Cashier operations additionally require cashier permissions. Native activation may retain historical legacy drafts, which cannot reconnect or
repost after cutover. Changing an active native backend is refused when it would
strand open or posted native sales and their returns.

Approving a connected native sale freezes its bill totals, reserves matching-price
central snapshot sources and records any authorized shortage in one transaction.
The invoice then remains pending for cashier collection. Cashier settlement uses
the frozen approval snapshot and never deducts stock again. Repeated approval and
settlement requests are idempotent, while reuse of a request token with changed
content is rejected. Sending an approved return to the cashier queues a central
stock restoration; refund collection creates no additional stock movement.
Missing historical approvals require review rather than reconstructed allocations.

Central posts the queued inventory operation. Offline sales reserve against the
last central snapshot until central accepts them and a replacement snapshot arrives.
The branch has no local inventory ledger. Native sales for stores without central
synchronization are rejected. Purchase receipts, opening balances and stock
adjustments are entered in central.

Posted sales retain totals, source quantities, unit conversion and service
classification. Local contract and promotion hooks calculate customer payments
and refunds. Employee return permissions and required manager authorization are
enforced on the server. Raw allocation, shortage, reversal, payment, refund and
cash-balance writes are forbidden. System administrators may cancel pending
native invoices by queueing the central reversal without creating payment or
refund effects. Cash counts are supplied by the optional cashier addon.

Configure the product's `ab_product_uom` category and default selling unit.
The category reference unit is the stock basis. Fractional reference quantities
are supported to eight decimal places. Units used by submitted native sales
cannot change their factors or categories.

Both Arabic catalogs accompany English source strings. Tests and synthetic
fixtures are kept under repository `scripts/`, outside runtime addon packages.
See `ab_independence_dev_plans/13_phase_1_6_execution.md` for measured validation
and remaining business/rollout gates. Accounting adapters are deferred.

The sold-without-stock report is read-only, independently permissioned and scoped
by the user's authorized branches. It records the sold, deducted and shortage
quantities with the approval reason. No scheduled or automatic shortage
reconciliation is performed.

The Inventory Stores section is hidden on the user form. The field, saved assignments
and existing permission checks remain unchanged.
