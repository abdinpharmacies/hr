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

Use the existing employee PIN and authorised store. Select the original sold
unit and a real, unexpired, mapped batch; verify the physical item before
submitting. A batch need not have a positive current balance. Ambiguous prior
return lines, unexpected stock history, unverified amounts, and returns which
cannot be safely restocked must be reviewed outside this workflow.

Submission commits a standard Pending return plus its frozen quantities and
refund amount, without making stock available. The existing delivery job
sends the return to Central and obtains a separate acknowledgement for the
exact batch and quantity. Only then does Branch add sellable stock and queue
its movement. Cashier uses the normal refund journal after acknowledgement.
If delivery is uncertain, retry the same document under the existing sync
workflow. Never create a replacement return to force delivery.

To retire the addon, turn off the parameter, finish pending refunds, and
verify both return and inventory delivery before uninstalling. No historical
sale, return, stock movement, payment, or receipt history is removed.
