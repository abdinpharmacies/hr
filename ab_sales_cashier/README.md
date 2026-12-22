# Central cashier journal

Central stores cashier data in **Cashier Accounts**, **Cashier Journal Entries**, and **Cashier Journal Lines**. Branch sends the actual signed journal lines; Central does not create a second monetary entry when it receives a close confirmation.

- Branch sends `cashier.journal` through the shared sales sync endpoint. Central posts validated openings, handovers, payments, and refunds with their original lines on receipt. A missing source document does not delay posting.
- If the source sale or return is missing, the Branch retries the same request to finish linking it. Central only settles a matching pending document with the same amount. The source mismatch is recorded on the posted journal for review, without changing the document or posting the lines again. Sale and return IDs are computed reporting values and are empty until the document has been verified.
- `/ab_sales_cashier/v1/handover/confirm` accepts `journal-close-1`. Central records the close report against the existing handover; it does not post the handover again. Reconciliation waits for the actual cutoff and checks the declared counts, transfers, and variances against the posted balances through that cutoff. A posted opening balance is included once. Identical retries reuse the journal or report; a changed payload with the same reference is rejected.
- **Cashier Close Reports** shows **Waiting for Journal** when the handover exists but its cutoff is not yet posted. **Needs Review** flags invalid counts or movements that do not match the declaration without reversing a posted handover. Reconciliation excludes that handover's own lines. Positive differences are over, negative differences are short.
- **Cashier Journal Lines** totals posted movements by store and account. Finance can see only journals in the user's allowed companies. The transport API continues to authorize the enrolled replica and its store before processing journal records.

## Branch record identity and extra fields

Journals and their lines retain their Branch `res_id` when provided. Central sets `db_serial` from the authenticated replica. The journal and line UUIDs remain the retry references. Administrators can use **Remap Sales Metadata** to apply eligible reporting metadata; monetary amounts, identities, and close reconciliation cannot be remapped.

See [Central cashier cutover](HANDOVER.md) for rollout and verification.
