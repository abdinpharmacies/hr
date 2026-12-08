# Central cashier journal

Enroll Branch with the existing sales API and handover transport group. This
module accepts versioned journal detail and close declarations without Queue
Job on Central. It still accepts the previous close summary protocol during
rollout.

**Cashier Journal Lines** totals only posted detail, grouped by store and
account. Legacy handover summary lines remain attached to their original entry
for audit. They do not contribute to that balance.

**Cashier Close Reports** shows a close as soon as it arrives. Waiting for
Journal means the source details through the cutoff have
not all arrived. The reconciliation shows the expected amount, declaration and
Short/Over per account. Positive difference is over; negative is short. Transfers
posted by the close affect later balances, not the pre-transfer expectation.
A known journal gap is never treated as a zero balance.
