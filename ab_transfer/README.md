# Branch Stock Transfers

**Transfers → Dashboard** is the landing page for backend users with
transfer access. Pick an authorized store to review pending outgoing
transfers, incoming receipts, and today's dispatches in your Odoo timezone.
Dispatch operators can still review legacy server drafts and transfers
already queued for dispatch. New browser drafts are visible in Transfer POS,
not on the dashboard. The cards open the
existing Transfer POS, incoming Pending Stock, and Transfer History screens.
**New Transfer** starts with the selected dashboard store. You can change
**From Store** to another authorized store before adding transfer lines.
The dashboard itself does not reconcile or post stock.

Incoming counts come from Central. **Unavailable** means Central could not
supply the count; a `+` indicates that there are more receipts than the
bounded lookup counted. Outgoing counts use current Branch records.

Open **Stock Transfers → Transfer POS** in the backend, or **Transfer POS**
from Sales POS without leaving the current bill. Select an authorized store
in the backend. From Sales POS, the origin and operator come from the active
employee session. Select an authorized destination, then find products by
name, code, or barcode. **Advanced Search** contains quick price, product
type and source-stock filters alongside Odoo's custom filter editor. The
catalog opens with **In Stock Only** enabled; clear it to see all products. Click a
product card to add the next unused in-stock batch as a new line. Clicking
again never changes an existing line's quantity. Use **F2** to focus search,
**↑/↓** to select a result and **Enter** to add it. **F9** opens exact barcode
search; scanners configured with an **F12** prefix and **Enter** suffix can
scan directly. If multiple products match, choose the result before adding it.

The cart and refresh icons check live stock at the source store. The cubes
icon shows the cached total and opens the Sales POS store balance breakdown.
Hover over the icons for descriptions. Cached balances never authorize an
allocation. Each transfer line shows one exact source batch, its expiry, and
available stock in its largest unit. Quantity entry defaults to the product's
sales unit when it is valid for the batch, otherwise to the largest available
unit. Enter a number, a decimal, or a division such as `1/2`. Typed decimals
are rounded to two places before validation (`0.499` becomes `0.50`;
`0.49` stays `0.49`). Explicit divisions retain their precision. The UoM
column shows the conversion to stock pieces; for example, `1/2` of a box
of 12 transfers 6 pieces. Recorded stock can include fractional pieces.
The line shows the transferable amount separately if less stock can be sent.
Switching units preserves the number of physical pieces. **Duplicate Line**
requires another unused in-stock batch. Use **F8 / Distribute Stock**
to review and allocate requested pieces across source batches. The same batch
cannot be submitted twice in one new Transfer POS dispatch.

Use **Add from Excel / CSV** to paste `Code` and `Qty` as tab-separated Excel
cells or comma-separated text. Extra columns are ignored when `Code` and `Qty`
headers identify the columns. Quantities are in the product's default sales
unit. The preview splits them across eligible batches by earliest expiry and
shows shortfalls on the same rows. **Add Available Lines** updates the draft
without submitting it. On **Return via Existing Route**, select a receipt first:
the same dialog fills return quantities only from that receipt and within its
current return limits. **Clear Pasted Data** clears the preview and its browser
IndexedDB cache without removing quantities already added to either workflow.

The numbered slots and **Save Draft** keep ordinary drafts only in this
browser's IndexedDB, scoped to the database, operator and source store. Drafts
do not reserve stock, create a server record or follow the user to another
browser. Click **Submit Transfer** to see what needs fixing, such as a
missing destination or stock move reason, a quantity that doesn't convert
to whole pieces, or insufficient batch stock. A valid submission verifies
current stock and stages the dispatch. If its outcome is uncertain, use
**Retry Original Request** rather than creating another transfer.

The Sales POS **Pending Stock** badge counts incoming purchases, transfers,
and actionable reservation release batches at the active store. Existing
purchase and transfer confirmations retain their workflow.

The backend **Transfers → Pending Stock** also shows the Central Pending
Store balance grouped by inventory header and batch for each authorized
store. Movements without an inventory header are shown under
**Uncategorized**. An authorized receiver can **Receive** verified standalone
stock from this table. Unverified or ambiguous rows stay read-only. If
confirmation is interrupted, use **Retry Original Request**. Branch makes the
stock sellable only after Central acknowledges the same receipt.

In **Reservation Releases**,
a receiver with access to the selected store may review the rows and choose
**Receive**, without entering a count. This section is available in the
backend and to POS employees whose PIN session grants transfer receive access.
Use **Reject** with a reason to cancel an incoming transfer or to move a
reservation release back to Pending Main on Central. A rejected transfer
creates a linked return receipt (`/R`) for the sending store. It receives
the stock in normal **Pending Stock** once the pieces are physically back.
Leave return receipts pending if the pieces are not back; do not bounce
them to the original destination. All decisions require Central to be online
and apply only to the displayed pending snapshot.

Give backend users **Transfer Reader**, **Stock Receiver**, or **Transfer
Operator** as appropriate, and assign stores in their inventory settings.
POS uses the existing employee transfer and purchase-receipt permissions.
The current replica and the selected store must match Central enrollment.
Submission requires an online Central connection, an authorized route, and
verified stock with valid Central mappings for the selected batches. Other
stock operations, including sales awaiting stock reconciliation, are not a
store-wide submission blocker. Configure transfer routes on Central. Branch
Sales can still use verified local stock during a later outage.

1. Create a draft from an approved origin, destination, and batch. Batch
   search reads the Branch ledger (`ab_inventory`), including local holds.
2. Submit it. The outgoing pieces are reserved locally before Central
   confirmation, so offline Sales cannot allocate them. Central records a
   negative `saved` movement at the sender and a positive `pending_store`
   movement at the receiver. Branch converts its temporary hold to the saved debit. The destination sees the transfer without any
   sellable increase.
3. Open **Pending Stock** in Sales POS or **Pending Receipts** in Transfer POS
   at the destination. Review the batch table and choose **Receive** for the
   displayed transfer. If the receipt differs from what arrived, leave it
   pending. Branch rechecks the current transfer before submitting the
   confirmation; no incoming batch is sellable until Central confirms.
4. If the sending store instead cancels before receipt, the destination
   can no longer receive it. The sending store receives the new return receipt.

When a request times out, use **Retry Original Request** on the same row.
Do not recreate the transfer. Refreshing **Outgoing** at the sender
also reads back Central outcomes for unresolved outgoing stock reservations.
You can use **Refresh Status** in Transfer History for a specific document.
The sender stays debited until it receives any physical return. When receiving, Branch imports missing batch definitions from
the original Central transfer before confirmation. Products, units, and
taxes must already exist locally; conflicting definitions for posted batches
are not overwritten.


## Add lines from a previous receipt

In the draft editor, select **Add from Previous Receipt** and find a saved
purchase receipt or received issue slip by number or date. Select any number
of available batches across receipts, then add them to the draft. Each
imported line keeps its original batch and starts at zero pieces. Edit the
quantities in the draft; zero-quantity imported lines are not submitted.

**Store Transfer** uses the normal destination. **Reserve for Return/Action**
shows the source store as the destination and keeps the draft lines intact.
**Send Reservation to Central** is available after the branch verifies Central
support and the draft contains a positive quantity. No stock is reserved by
opening the picker or changing modes.

Sending stages a local hold. Central moves the same quantity from saved stock
to `pending_main` in the same store. On acknowledgement Branch converts its
existing hold to a saved deduction, keeping the sellable quantity unchanged.
Use **Retry Original Request** in **Outgoing** if the acknowledgement did not
arrive. Use **Cancel Reservation** to release an unused reservation. After Central uses **To Store**, the reserved quantity stays pending.
A Branch receiver confirms the staged quantity in **Pending Stock**. Central
must acknowledge that original request before Branch credits the release. If
the reply is lost, retry the same confirmation or let the existing job
reconcile it. The original reservation debit and release stay visible.

## Existing route to return a purchase or issue slip to Central

In **Headers** → **Outgoing**, select **Return via Existing Route**. An issue
slip is a received stock transfer. Find the receipt by date or document
number, then enter the pieces to return from each receipt line.

Configure the system parameter `ab_transfer.return_destination.<sender code>`
with the Central destination store code on both systems. Central must also list
the destination in the sender replica's allowed transfer destinations. Upgrade
the Central receiver before enabling the route on Branch.

Branch reserves the pieces immediately and keeps the original request visible
in **Outgoing**. Scheduled synchronization and **Retry Original Request**
submit the same transfer UUID. Central credits the received stock only after
the receiver confirms the full quantity.

Historical purchase invoices are searchable by receipt date. To also enable
invoice-number search, run `backfill_return_purchase_numbers` as a Settings
administrator on Branch after Central is upgraded. Pass the actual Branch
store ID in the Odoo shell and use the returned cursor until it reaches zero.
Review the result before committing the shell transaction::

    before = 0
    while True:
        result = env['ab_transfer_header'].backfill_return_purchase_numbers(store_id, before)
        print(result)
        before = result['next']
        if not before:
            break

The backend and Sales POS Pending Stock popup share the same inventory view. POS uses the active employee session and store; standalone confirmation uses the existing receive permission. The badge counts actionable standalone headers and interrupted receipts once, in addition to the existing receipt types.

Pending Stock shows one table per inventory header. Where receipts share a
header, their buttons still act only on their own lines. The price columns show
the recorded selling price in the product's largest and smallest units; an
unavailable quote is left blank. No purchase cost is shown.

## Printing transfer slips

In the Transfer screen, select a document in **Outgoing** or **Transfer History**
and use the compact **Print PDF** button to print its slip. Reservations do not
show this button. The backend **Print → Stock Transfer Slip** action is also available.

In Pending Stock, including the Sales POS popup, use **Print PDF** above the
stock table. It prints all document lines with the existing eight columns on
A4 landscape. Transfers include a centered title, document references, both
stores and signature spaces. The duplicate **Print Transfer Slip** button in
incoming Pending Stock receipt details remains removed.

The slip includes the document number, date, both stores, status, products,
batches, expiry dates, quantities, transfer units, and signature spaces. Missing
verified conversion information is shown in pieces. Print PDF uses the authorized stock rows already loaded in Pending Stock; it
does not send another transfer request, confirm receipt or change stock.
