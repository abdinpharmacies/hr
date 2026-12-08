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

## Branch record identity and extra fields

Journals and their detail lines carry the actual Branch `res_id`. Central
supplies `db_serial` from the authenticated replica and links detail lines to
the Central header. Existing journal and line UUIDs remain the retry
references. Older payloads without source IDs still work; Central does not
guess their Branch IDs.

Central retains unmapped header and line keys in `json_metadata`. In
**Cashier Journal Entries** or **Cashier Journal Lines**, administrators can use
**Remap Sales Metadata** to apply eligible same-name reporting fields.
Posted amounts, accounts, identity and x2many fields are not remapped.
