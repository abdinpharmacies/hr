# Branch POS and shortage reconciliation

Internal users can enter the Branch POS and Cashier. Bill submission and
cashier payments still require an active employee PIN session for that Odoo
account and its enrolled store, with the corresponding employee permissions.
Drawer handover, refunds, receiving and inventory access are separate.

An administrator enables **Reconcile Shortage Stock** on the intended role
under **Employee Access → Roles**. It is off on all roles by default. An
employee whose role has it enabled can open **Sold Without Stock** in the
PIN-authenticated POS for their active store, even without an open draft.
The panel shows a count of all bills awaiting stock, including those that
cannot be reconciled yet. It stays available at zero; a missing count is not
shown as zero. Search by bill number, product name or code to see the quantity
still needed in the sale unit. Use **Reconcile bill** once the missing stock has been saved
on Branch. The old bill-form action does not authorize posting. No Central
connection or per-store activation is required to reconcile against verified
Branch saved stock.

Reconciliation considers only available, unexpired quantities backed by
saved entries in that store's Branch ledger, with verified batch mappings.
The batch must match the original sold price after unit conversion, but its
expiry date does not have to match. Reconciliation deducts only what the bill
still needs and keeps any unfilled quantity outstanding. If nothing qualifies,
the bill and stock are unchanged. Central is not queried to authorize the
employee or allocate stock. The existing queue dispatches the result after
Branch commits it.

Branch queues the full bill when submitted even without a stock deduction.
The shortage is independent of the bill's delivery state. Reconciliation
appends the missing saved quantity and queues only those new movements,
without resending the invoice or changing payment. A legacy bill
without verified posting data is not admitted to the new reconciliation or
sync queue automatically.
