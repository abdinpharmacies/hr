# Central cashier treasury

This **dev-migrate19** addon is the Central side of the online handover. Use it with `ab_sales` (Branch Sales Receiver), not the Branch POS or the legacy local `ab_sales_cash_shift` workflow. Install on a receiver database; converting an old operational cashier database with outstanding funds requires a separate reconciled cutover. Back up and deploy Central before enabling any branch drawer.

## Configuration and access

- Enable **Receive branch sales** for the enrolled replica. Grant **Cashier Handover API** to the existing Inventory Writer account, retaining the replica/store and company restrictions. This is not a cashier login. The key stays on the Branch server.
- A **Wallet Configuration** operator configures **Cashier Wallets**. Set the store assignments, sequence, **Cash Wallet**, **Allow Collection**, **Allow Return**, **Can Receive Handover Transfers**, and **Show Balance To Cashier**. An empty store list makes an active wallet available to every authorized store, including newly added stores. Select stores to restrict it; clearing the last assignment makes it global again. Review existing unassigned wallets before upgrading. Archive rather than delete. A wallet already distributed to a store cannot change its cash classification.
- Example: *Cash* = cash/collection/return; *Visa 1* and *Visa 2* = separate collection wallets; *Branch Treasury* = cash/relay, no collection or return. Treasury is a destination, not a purpose. Public references identify wallets across databases regardless of local IDs or subsequent renames.
- Assign relevant inventory stores and companies to **Head Cashier** and **Treasury Finance** users. **Cashier Treasury → Drawer Handovers** shows declarations, differences, exact branch document/payment references and remaining drawer cash. **Treasury Transfers** records custody, Finance review, and partial dispositions.

## Online contract

Branch calls `POST /ab_sales_cashier/v1/handover/{wallets,prepare,confirm,status}` with the existing bearer, `X-Odoo-Database`, `X-Branch-Replica` and the enrolled database origin. Wallet replication returns only the selected authorized store's catalog. Non-catalog calls require the store, employee code and stable handover reference. Only these four named treasury routes accept the scoped synchronization transport.

Prepare verifies the signed-in branch's reported split totals against **already received, final** sale/return documents from the same replica and store. The signed cutoff covers the exact allocations, opening balances, and wallet configuration. Hidden expectations and raw allocations are not returned to the branch UI. HTTP 425 means original sales/payment receipts are still pending; 409 is retryable, while stale/invalid declarations require refreshing. The endpoint accepts at most 2 MB and 15,000 allocation lines in one handover; schedule regular drawer closes.

Confirm locks the store, validates the current cutoff, records the header, per-wallet lines, unique payment membership and purpose-bearing transfers in one transaction. A document cannot appear in two shifts, even under changed allocation references. A closed reference returns its original receipt on retry. No public workflow edits confirmed declarations. For cash, `carry = declared - transferred`; the unique next store handover takes that carry exactly once. Noncash carry is zero.

A transfer starts **awaiting physical receipt**. The head cashier records receipt when custody actually changes. A bank deposit requires the company's bank account, a reference, and an amount within the received remainder. An expense additionally requires Finance approval of the transfer purpose; rejection does not change the handover or spend the funds. Partial deposits/expenses retain their own immutable references, actors and amounts. These are treasury custody records, not accounting journal entries.
