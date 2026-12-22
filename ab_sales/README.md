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
