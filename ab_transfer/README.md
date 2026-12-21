# Branch Transfer Receiver (Central)

Install `ab_transfer` before enabling the Branch addon. Each eligible store
must be assigned to a single transfer-enabled replica with an enrolled Sales
stock API user, the existing Branch UUID, and the right store and company
scope. In the replica form, enable **Stock Transfers** and explicitly select
the destinations it can dispatch to. Do not enable a store until its Branch
ledger and batch mappings are reconciled, its sending store is online-only
for stock posting, and parallel transfer workflows are disabled for that route.
Leave the enrollment in place until open transfers and retries are reconciled.

The receiver uses the existing JSON-2 Sales stock API and separate transfer
actions. Confirmed dispatch deducts the sender's verified saved stock and
stages only the destination credit in Pending Store. On rejection or sender
cancellation before receipt, Central cancels the original destination credit,
keeps the original debit, and creates a linked return receipt (`/R`). The
sender receives it through normal Branch Pending Stock once the pieces are
physically back. A return receipt cannot be rejected again; leave it pending
and resolve any discrepancy before receiving.

The two reporting models are read-only to users. Both retain the originating Branch `db_serial` and
`res_id`. Central-generated returns use serial `0` and link to the original
Central header and lines via `res_id`. In the inventory ledger, `res_id`
instead refers to the local Central reporting line. No serial is copied onto
the movements. The Central inventory header links both stores. The original
request and result are retained in the transfer event journal.

Verify the first shipment on real, approved stock, including both ledgers
and a retry of the original request. A live cancellation check requires a
genuine cancellation, and the receiver must verify the stock is back before saving the return.

For returns to Central, add the receiving store to the Branch replica's allowed
transfer destinations. Configure `ab_transfer.return_destination.<sender code>`
in System Parameters with the receiving store code, and use the same setting
on Branch. A return can target a local Central store. The existing enrollment
requirement still applies to ordinary transfer destinations.

The Central receiving leg stays pending at Main until an authorized receiver
opens the return in **Stock Transfers → Branch Transfers** and chooses
**Confirm Receipt**. Receiver access follows the destination HR department or
Transfer Manager access in the destination company. Confirm only when every
line's full quantity has arrived.

## Same-store stock reservations

Unlike transfers, **Reserve for Return/Action** does not have a receiving store.
The posting records both a negative saved movement and a positive `pending_main`
movement for the original store and batch. Both legs commit together under an
existing replica/store authorization and the original request reference.

For a purchase notice, select the original invoice, including a saved invoice
with pending stock, and use the reserved batch. The notice consumes the
`pending_main` quantity without deducting saved stock again. For a receipt from
another store, an unlinked supplier notice can use a reservation only when the
supplier and reservation store can be determined unambiguously.

Before use, Branch can cancel the original reservation. If a later purchase
notice has already drawn from the store/batch pending pool, Central refuses to
release the whole reservation.

### Return part of a reservation and release the rest

Central keeps new reservation movements under the existing purchase,
opening-balance, or same-store batch header. A reserved batch without a
matching header uses a reservation header. Credit notices post negative
pending movements under the stock header, rather than creating a second
inventory header; the movements still refer to the notice lines.

Open **Pending by Batch** in Pending Inventory. **To Store** moves the signed
net of each batch from Pending Main to Pending Store. **To Store All** applies
that rule independently to each batch. **To Main** reverses the pending-store
step. For enrolled Branch stores, Central cannot manually **Save** these
balances. The destination store reviews and confirms a **Reservation Release**
from Branch Pending Stock. Central verifies the signed balance and records the
approval once; Branch posts the released pieces against its original hold.
Ordinary Branch purchase receipts and incoming transfers keep their own
confirmation workflows. A destination receiver can reject an incoming
transfer with a reason; the sender receives the linked return in Pending Stock. A receiver can also reject a staged reservation batch
with a reason, moving the selected balance back to Pending Main without
crediting Branch stock. Central rejects stale snapshots and records the first
successful decision so retrying it cannot move stock again.

Branch **Pending Stock by Inventory Header** reads Central's positive net
Pending Store balances per store, inventory header, and batch. Movements
without an inventory header are listed under **Uncategorized**. The overview
offers **Receive** to the destination store’s authorized receiver when the
header holds standalone positive pending stock with valid batches. No
transfer, purchase, or reservation is created. Those workflows keep their
own receipt actions; uncategorized and ambiguous balances stay read-only.
Central saves only the confirmed stock and records the original receipt so
Branch can safely retry without another stock posting.

The **Lines** tab is read-only. For same-store reservations the original credit
and any return debits remain traceable and stage transitions add signed
movements. Existing purchase and opening-balance receipts stage their signed
movements together. Historical notice debits are used only when the receipt
can be identified safely; negative or ambiguous balances require review.

The Branch backend and POS use the same pending inventory projection. A header may appear again for a later pending batch. The standalone receipt validates only its own current movements; purchase, transfer and reservation movements retain their original receipt paths.

## Printing transfer slips

Open **Stock Transfers → Branch Transfers**, open a document, and choose
**Print → Stock Transfer Slip**. The PDF includes the document number, date,
sending and receiving stores, status, products, batches, expiry dates, quantities,
transfer units, and signature spaces. Quantities use the recorded batch conversion;
when a verified conversion is unavailable, the report explicitly uses pieces.
Printing does not dispatch, receive, or change inventory.
