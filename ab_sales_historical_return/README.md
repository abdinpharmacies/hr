# Historical Sales Return — Branch

This addon adds a separate **Historical Return** action for saved non-native
bills. The Branch verifies the paid bill and its lines locally. There is no
Central import of the original invoice. Native bills still use **Return**.
Configure matching Central Cashier wallet references before activation.

Before enabling the workflow, an administrator must verify that the Branch
database includes the complete prior-return history and that the legacy
system cannot concurrently accept new returns. Then set
`ab_sales_historical_return.history_verified` to `1` in System Parameters.
Without that confirmation the addon cannot post. Reset the parameter when
the history is uncertain or the temporary workflow is closed.

Use the existing employee PIN and authorised store. Lines load automatically in
the product's largest configured return unit; Total Return Invoice uses only the
remaining returnable quantity. There is no manual batch selector. Stock is
assigned to the newest eligible registered source in the same store, falling
back to the newest registered source if all are expired. Sources with zero net
stock remain eligible for a credit. An expired credited source remains excluded
from sellable stock. No registered source produces a direct stock-return error.

Verified unfulfilled quantities are refunded financially first, without a batch
or stock movement. A historical shortage marker without a verified quantity is
rejected rather than treated as proof that the whole line was not delivered.
Without evidence of the unfulfilled quantity, a flagged legacy line cannot be
split. A non-stock service does not require a batch. The paid amount and line
amounts must agree before a historical refund can be submitted.

For non-contract bills with a single original fixed-price or order percentage
offer on explicit products, the return uses the original line discounts if
the offer is unchanged since the bill was created and its allocation matches
the saved gross, discount and paid totals. A sub-currency difference in the
gross total is accepted only if rounding each line in the bill's currency
reproduces the saved gross exactly. Unverified amounts need review.

Submission commits the Pending return, saved stock credits and delivery queue
together. Central receives an audit receipt for the new return, followed by
its saved movements through the usual inventory queue. Financial-only returns
have no inventory movements. Cashier can refund after Central acknowledges the
new return receipt. Retry uses the same return, batch and movement identities.
Deploy the matching Central receiver first.

To retire the addon, turn off the parameter, finish pending refunds, and
verify both return and inventory delivery before uninstalling. No historical
sale, return, stock movement, payment, or receipt history is removed.
