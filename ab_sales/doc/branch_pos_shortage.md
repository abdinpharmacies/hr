# Branch POS and shortage reconciliation

Internal users can enter the Branch POS and Cashier. Bill submission and
cashier payments still require an active employee PIN session for that Odoo
account and its enrolled store, with the corresponding employee permissions.
Drawer handover, refunds, receiving and inventory access are separate.

An administrator enables **Reconcile Shortage Stock** on the intended role
under **Employee Access → Roles**. It is off on all roles by default. An
employee whose role has it enabled can open **Sold Without Stock** in the
PIN-authenticated POS for a Branch-owned store, even with no draft open.
Search by bill number, product name or code to see the quantity still needed
in the sale unit. Use **Reconcile bill** once all missing stock is available.
The old bill-form action does not authorize reconciliation.

Reconciliation considers only available, unexpired quantities backed by
saved entries in that store's Branch ledger, with verified batch mappings
and the bill's existing price and unit rules. It reserves only what the bill
still needs. Insufficient stock leaves the bill and stock unchanged. Central
is not queried to authorize the employee or allocate stock. The existing
queue dispatches the result after Branch commits it.

Central-managed stores cannot use this action even if Branch has saved
movements for them. A supported stock-ownership cutover is a separate
administrative process; it must not be used to bypass unresolved bills or
to make a verification pass.
