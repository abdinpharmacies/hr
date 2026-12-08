# Branch Stock Transfers

Open **Stock Transfers → Transfer POS** in the backend, or **Transfer POS**
from Sales POS without leaving the current bill. Select an authorized store
in the backend. From Sales POS, the origin and operator come from the active
employee session. Select an authorized destination in the store field, add
products from the local stock cards, and review the batches in **Transfer
Lines**. **Submit Transfer** saves the draft and dispatches the same document;
use **Save Draft** to keep it without dispatching.

The Sales POS **Pending Stock** badge counts incoming purchase and transfer
documents at the active store. Its window shows both queues when the employee
has access. Purchase receipts retain their existing approval process.

Give backend users **Transfer Reader**, **Stock Receiver**, or **Transfer
Operator** as appropriate, and assign stores in their inventory settings.
POS uses the existing employee transfer and purchase-receipt permissions.
The current replica and the selected store must match Central enrollment.
Dispatch requires an online Central connection, no unresolved stock
operations for the sending store, and valid Central batch mappings.
Resolve POS bills awaiting stock reconciliation before dispatching.
Configure transfer routes on Central. Branch Sales can still use verified
local stock during a later outage.

1. Create a draft from an approved origin, destination, and batch. Batch
   search reads the Branch ledger (`ab_inventory`), including local holds.
2. Dispatch it. The outgoing pieces are reserved locally before Central
   confirmation, so offline Sales cannot allocate them. The destination sees
   an incoming transfer without any sellable increase.
3. Open **Pending Stock** in Sales POS or **Pending Receipts** in Transfer POS
   at the destination. Count the
   physical pieces shown per product across all batches. If the totals do not
   match, leave the receipt pending. Central must confirm the entire receipt
   before any incoming batch becomes sellable.
4. If the sending store instead cancels before receipt, the destination
   can no longer receive it. Confirm physical return at the sending store
   before releasing the reservation.

When a request times out, use **Retry Original Request** on the same row.
Do not recreate the transfer. Refreshing **Outgoing** at the sender
also reads back Central outcomes for unresolved outgoing stock reservations.
You can use **Refresh Status** in Transfer History for a specific document.
The stock remains deducted until the sender's ledger has reconciled the
confirmation. When receiving, Branch imports missing batch definitions from
the original Central transfer before confirmation. Products, units, and
taxes must already exist locally; conflicting definitions for posted batches
are not overwritten.
