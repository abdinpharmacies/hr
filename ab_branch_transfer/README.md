# Branch Transfers

Install `ab_branch_transfer` on the branch and `ab_central_transfer` on Central. The branch POS uses the existing native inventory connection and the employee's transfer permissions. Central owns requests, shipments, batches, stock movements, receipts, and confirmation history.

**Central compatibility:** Before rollout, verify the transfer endpoint on the target Central build. In the December 5, 2026 `dev-migrate19` checkout the controller requires `ab_central_sync_operation`, supplied by `ab_central_sync_native`. The Central `ab_sales` manifest excludes that addon even though it is a dependency of the native stack. Installing `ab_central_transfer` alone is therefore insufficient on a clean Central database. A compatible Central build and a successful two-store stock reconciliation are required before enabling transfers on branches.

## Cutover

1. On a restored branch database, check the installed modules and outstanding sync operations. Replace `ab_sales_transfer` before enabling the new launcher. Installing this module does not drain or migrate another module's queue.
2. Verify the configured Central destination, Inventory Writer credential, replica serial, and store enrollment. Both transfer stores need eligible native ledgers. Use the existing **View Transfers**, request, dispatch, and receive permissions on the employee profile.
3. Pilot a request, dispatch, and receipt on test inventory. Verify both stores against Central, including that retrying a confirmation changes stock only once. Check POS store switching with and without an open bill.
4. Retire the old branch sync and model gateway separately after reconciling their queues. They are not dependencies of this addon.

## After a lost reply

Use **Retry confirmation** in the same browser tab, signed in as the same employee at the same store. Reopening the dialog or reloading the tab restores the original confirmation key and payload. Nothing is posted automatically while Central is offline. If the tab is closed, site storage is cleared, or access changes, reconcile the document and its confirmation history on Central before entering a new transfer. Reverting the branch UI does not reverse a transfer already posted on Central.
