# Branch Sales POS

## POS stock distribution and returns

- Prices select a stock-price/expiry group. Duplicate always adds an editable
  blank-quantity line; it does not open distribution or split quantities.
- F8 reviews the focused invoice product. Submit/F10 checks each product before
  Pre-Submit; a valid manual distribution is preserved.
- Distribution shows group balances, allocated quantities and the proposed line
  prices and total. It preserves the requested reference-unit quantity. Enter
  applies a valid proposal; Cancel/Escape leaves the draft unchanged.
- Automatic overflow allocation uses groups ordered by their oldest available
  original source. Sold Without Stock is limited to the actual product-wide
  deficit after all eligible groups are considered, and requires a reason.
- Branch rechecks the distribution under the stock lock. A stale allocation is
  rejected without committing a partial invoice; the cashier corrects the draft.
- Draft JSON retains groups and stock/shortage mode. Shortage rows do not debit
  stock. Reconciliation posts only the newly available quantity in the original
  group and leaves the remainder outstanding; payment does not debit again.
- Grouped returns load one row per original sale line. Financially return the
  unfulfilled quantity first, then credit only that line's actual stock sources
  in descending original-source order. Legacy stock returns show fixed batch
  rows and a separate verified financial-only row. Earlier confirmed returns
  count toward limits even before the refund is paid.
- Return and reconciliation serialize on the original bill and store. Repeated
  requests use their existing identity. Historical returns use the separate
  addon and retain its Central-before-credit/refund requirement.

## Browser-only sales-return drafts

Sales-return edits are saved in this browser's IndexedDB, not on Branch or
Central. The scope remains the database, user, employee, store and original bill.
The screen shows whether edits are saving, saved on this device, or unsaved.
Legacy localStorage drafts are imported with their original submission token;
the legacy copy is removed only after a matching IndexedDB copy commits.
Unsent drafts are not automatically expired. Concurrent tabs cannot silently
replace newer edits or revive a discarded draft.

If storage is full or unavailable, edits remain in the open screen. Keep the
window open and try editing again to retry saving. The browser also retries
when connectivity returns. No download/import or other new action buttons
are added to the return screen.

Submission requires a committed recovery token and checking state. If Branch
has not confirmed the result, use Check Return; do not create another request.
Browser data can still be cleared, evicted, or lost when private browsing ends.
No browser-only design guarantees persistence if storage is disabled or the
device closes before saving.
