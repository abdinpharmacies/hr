# Central Inventory Stocktaking

This is the Central variant. Install it from `dev-migrate19`; the Branch variant
is maintained separately on `branch19`. Install Central before enabling Branch.

The enrolled Branch connection submits committed stocktaking documents to the
Odoo JSON-2 method `ab_stocktaking_document.receive_document`. The receiver uses
the existing Sales API writer role and replica enrollment to validate origin,
store, company and batch references. It mirrors the submitted signed movements
once, with their original movement IDs. Retries must keep the original document
identity and body. A recovery waits for its original shortage document.

In **Stocktaking → Documents**, reviewers can inspect group counts, signed batch
allocations, original shortages, corrections and the mirrored inventory entries.
**Reconcile** records the reviewer and time; it creates no inventory movement.
The connection account cannot reconcile, even if it also has a reviewer role.

Assign the **Central Stocktaking Reconciler** role through normal Odoo user
administration. A Settings administrator assigns its allowed stores with
`ab_stocktaking_document.configure_reconciler(user_id, store_ids)`, using the
actual selected Odoo user and store IDs. This stores the validated assignment in
`ab_inventory_stocktaking.reconciler_stores.<user_id>` as a JSON list. No new user
or store fields are needed. Company record rules also apply to documents, lines
and allocations. An unassigned reviewer sees no documents. Settings
administrators can review stores in their active companies.

Counts use the batch's recorded reference unit, price and expiry. They do not use
the current catalog price. Missing receipt evidence, changed identities,
overdrawn batches, outstanding holds and invalid recovery links are rejected for
review. Posted documents, allocations and stocktaking movements are immutable.

English source strings and both `ar` and `ar_001` catalogs are included. Local
validation results and remaining rollout checks are recorded in `VALIDATION.md`.
