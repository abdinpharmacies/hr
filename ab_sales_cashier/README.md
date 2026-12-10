# Central cashier journal

Central stores cashier data in **Cashier Accounts**, **Cashier Journal Entries**, and **Cashier Journal Lines**. Branch sends the actual signed journal lines; Central does not create a second monetary entry when it receives a close confirmation.

- `/ab_sales_cashier/v1/handover/journal` accepts `journal-entry-1` for openings and handovers and `journal-entry-2` for sale payments and return refunds. Payment and refund entries must match the enrolled Branch's pending document and its amount.
- `/ab_sales_cashier/v1/handover/confirm` accepts `journal-close-1`. If the matching handover entry is not yet present, Central returns **Waiting for Journal** without creating a record. Otherwise it saves the declaration, fingerprint, and reconciliation on that handover header. Monetary handovers stay in draft on Central until all cutoff entries are present and the balanced variance and treasury pairs match the declarations. Only then are the lines written to the journal. Identical retries reuse the result; a changed payload with the same reference is rejected.
- **Cashier Close Reports** lists handover headers. A close remains **Waiting for Journal** until all preceding serials are present. **Needs Review** flags invalid counts or movements that do not match the declaration; a valid difference posts against Short/Over. Reconciliation uses the balances before the handover's transfer lines. Positive differences are over, negative differences are short.
- **Cashier Journal Lines** totals posted movements by store and account. Finance can see only journals in the user's allowed companies. The transport API continues to authorize the enrolled replica and its store before processing journal records.

## Branch record identity and extra fields

Journals and their lines retain their Branch `res_id` when provided. Central sets `db_serial` from the authenticated replica. The journal and line UUIDs remain the retry references. Administrators can use **Remap Sales Metadata** to apply eligible reporting metadata; monetary amounts, identities, and close reconciliation cannot be remapped.

See [Central cashier cutover](HANDOVER.md) for rollout and verification.
