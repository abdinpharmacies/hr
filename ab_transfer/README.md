# Branch Stock Transfers

Use **Stock Transfers → Pending Stock** in the backend, or open **Pending
Stock** in POS. The backend supports all authorized stores or a single store.
POS is limited to the active employee session and store. Released purchase
receipts use the existing Sales purchase approval process. Purchases and
transfers are handled separately; the list does not expose arbitrary ledger
movements for approval.

Give backend users **Transfer Reader**, **Stock Receiver**, or **Transfer
Operator** as appropriate, and assign stores in their inventory settings.
POS uses the existing employee transfer and purchase-receipt permissions.
The current replica and the selected store must match Central enrollment.
Dispatch requires an online Central connection, no unresolved stock
operations for the sending store, and valid Central batch mappings.
Resolve POS bills awaiting stock reconciliation before dispatching.
Configure transfer routes on Central. Branch Sales can still use verified
local stock during a later outage.

1. Create a draft from an approved origin, destination, and batch.
2. Dispatch it. The outgoing pieces are reserved locally before Central
   confirmation, so offline Sales cannot allocate them. The destination sees
   an incoming transfer without any sellable increase.
3. Confirm full receipt at the destination, or record a discrepancy without
   making the incoming pieces sellable.
4. If the sending store instead cancels before receipt, the destination
   can no longer receive it. Confirm physical return at the sending store
   before releasing the reservation.

When a request times out, use **Retry Original Request** on the same row.
Do not recreate the transfer. Refreshing **Pending Stock** at the sender
also reads back Central outcomes for unresolved outgoing stock reservations.
You can use **Refresh Status** in Transfer History for a specific document.
The stock remains deducted until the sender's ledger has reconciled the
confirmation. Receiving stock with an unmapped batch is blocked before posting.
