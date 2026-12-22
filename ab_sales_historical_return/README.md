# Historical Sales Return — Branch

This addon adds a separate **Historical Return** action for saved
non-native bills. A verified copy of the original paid invoice and lines must
exist on Central. Existing native bills still use **Return**. Configure
matching Central Cashier wallet references for this store before activation.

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
The existing paid-invoice reference response may provide unfulfilled_qty in the
original sold unit. Absent that evidence, a flagged legacy line cannot be split.

Submission commits a Pending return with frozen original-line references,
quantities, amounts and physical sources. The existing delivery job confirms the
return document on Central. Financial-only returns need that confirmation before
Cashier can refund, but do not request a fictitious stock acknowledgement. Stock
portions additionally require the existing exact-batch stock acknowledgement
before Branch credits inventory and permits the historical refund. Retry the
same document; its selected source and operation token do not change.

Deployment requires compatibility with the existing Central endpoints. The
Central counterpart inspected during development requires a nonempty stock
acknowledgement covering every return line and rejects expired sources. This
blocks expired-fallback and mixed financial/stock historical deliveries until
Central supports those cases. Branch keeps those returns uncredited and
unsettleable on rejection. Central changes are outside this addon change; do not
create dummy movements or substitute a different source to bypass rejection.

To retire the addon, turn off the parameter, finish pending refunds, and
verify both return and inventory delivery before uninstalling. No historical
sale, return, stock movement, payment, or receipt history is removed.
