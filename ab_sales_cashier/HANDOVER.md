# Branch cashier: split bills and online drawer handover

This is the **branch19** side. Use the matching **dev-migrate19** Central treasury addon and receiver. Normal E-Plus operations are unchanged. Native stores retain their existing cashier until an administrator explicitly enables the new workflow. There is one physical drawer per store and one responsible PIN-authenticated employee at a time.

## Before enabling a store

1. On Central install `ab_sales_cashier` for the Branch Sales Receiver, assign the replica its allowed sales stores and enable **Receive branch sales**. Use the enrolled Inventory Writer and grant it **Cashier Handover API** access. Configure the wallets and their store assignments there.
2. On Branch install/upgrade `ab_sales_cashier` and its `ab_sales_inventory` dependency. Enable employee cashier access. Check the existing Central HTTPS connection, database, API key and replica enrollment. The drawer binds to this destination; changing database/URL/origin is a separate reconciliation, not a way to retry.
3. Verify store codes match on both sides, the branch employee's `accid` identifies exactly one active Central employee, and the store/company currency matches the API user's Central company currency. Use a non-manager cashier service account. The branch must be using the supported offline-sales receiver flow, not the older `ab_branch_sync` journal or an enabled local `ab_sales_cash_shift` drawer.
4. Back up first. Between handovers, reconcile and clear the old drawer. In **Sales → Configurations → Enable Online Drawer Handover**, select the store and **Download Wallets**. For existing native settlements, select the verified historical cash wallet. Only confirm if those transactions have been reconciled, the historical attribution is correct and the opening cash is zero. Old tender histories from a shift ledger cannot be guessed. Enabling creates linked historical allocations, without replaying a payment, refund or stock movement. Historical allocations never enter a new handover.

Wallet configuration is read-only on Branch. The existing privileged store replication run refreshes scoped wallet catalogs after stores. **Download Wallets** also refreshes them explicitly. When Central is unreachable, collection uses the last replicated configuration. A configuration change takes effect locally after refresh; an assignment removal does not cancel existing payments.

## Daily operation

- The first successful payment takes ownership of the store drawer. A sale offers collection wallets; a refund offers return wallets. The first eligible cash wallet in sequence gets the initial amount. With no cash wallet, allocate manually. Save writes one `ab_sales_payment` per nonzero allocation and one existing native settlement identity, atomically; a retry does not move money twice.
- **Close Cashier** contacts Central. Missing paid/refunded documents must reach the sales receiver before handover. A hidden wallet's expected amount is omitted from the response. Enter each declaration (zero is explicit). A split bill counts once per participating wallet but once in the shift's bill count.
- For physical cash, optionally allocate transfers to authorized relay wallets, each with a positive amount and purpose. Explicitly select **Leave remaining cash in this store drawer for the next cashier** for any remainder. Electronic receipts are reconciled but do not become a cash float.
- A changed cutoff requires a fresh preview. Variances do not prevent confirmation. Only the confirmed response reveals the cash differences and the carry-forward. Reopen on a lost response; Branch checks the original reference and marks exactly the confirmed allocation lines. **Previous handover result** is available to its cashier from the next preview. No Central connection means no final handover.

For a historical reconciliation, `ab_sales_payment.payment_id` identifies the original settlement. For new periods `shift_reference` identifies the immutable Central header; `prepared_ref` alone is not proof of handover.
