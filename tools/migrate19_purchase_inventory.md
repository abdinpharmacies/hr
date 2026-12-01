# Purchase inventory rehearsal

Run the external tool explicitly with the Odoo virtual environment. Keep snapshots, database dumps, connection settings, API keys, approved evidence and generated reports in a private directory outside every Git worktree. The tool connects only to PostgreSQL. The rehearsal excludes filestores and attachment references.

## Capture a legacy database

Quiesce business writers, cron and the replication workers for a cutover baseline. Verify the host, port, database UUID, database name and addons path against the intended development instance. Back up the database and retain its matching code. Keep the legacy registry active through both commands.

```bash
python tools/migrate19_purchase_inventory.py prepare --config "$legacy_config" --database "$db" --run "$capture"
python tools/migrate19_purchase_inventory.py check --config "$legacy_config" --database "$db" --run "$capture"
```

The run directory must be new. Both operations use a consistent read-only transaction. Check compares the capture with current records and exports package candidates, document classifications, pending outgoing amounts and individual exceptions. Counts can overlap. A nonzero exit blocks conversion. A submitted invoice and an outstanding journal each need independent receipt evidence.

## Convert a synthetic purchase fixture

The write path currently supports synthetic purchase-line fixtures with identified old packages, full-line movement references, known received and outstanding lines, and independently specified physical quantities. It checks the fixture marker, capture UUID, server and database identity, evidence hash, and snapshot checksums. A historical database without fixture provenance is ineligible. Never set the fixture marker on a business database.

The fixture generator records its UUID in the synthetic database parameter `migrate19.synthetic_fixture` and writes a private JSON object containing:

- `fixture` matching that seed UUID.
- `units` with product ID, legacy unit ID, target unit ID and physical smallest units per target reference, keyed by `product`, `legacy`, `target`, and `small_per_reference`.
- `movements` keyed by original movement ID with the documented `pending` or `saved` disposition.
- `stock` with one independently counted row per `store`, `product`, and `source`, including `posted_small` and `reserved_small`. This purchase-only rehearsal supports zero outgoing reservations.

Read `run_id` from the capture manifest's `run` field. Use a local configuration pointing at the private fixture cluster for both code revisions. The following order passed on two runs.

```bash
tool=(python tools/migrate19_purchase_inventory.py)
evidence_args=(--database "$db" --run "$capture" --run-id "$run_id" --evidence "$fixture_evidence")
"${tool[@]}" check --config "$legacy_config" "${evidence_args[@]}"
"${tool[@]}" apply --phase pre-upgrade --config "$legacy_config" "${evidence_args[@]}"
"${tool[@]}" apply --phase pre-upgrade --execute --config "$legacy_config" "${evidence_args[@]}"
odoo-bin -c "$candidate_config" -d "$db" -u ab_product,ab_product_source,ab_inventory,ab_purchase,ab_purchase_ob,ab_store --stop-after-init --no-http --max-cron-threads=0
"${tool[@]}" apply --phase post-upgrade --config "$candidate_config" "${evidence_args[@]}"
"${tool[@]}" apply --phase post-upgrade --execute --config "$candidate_config" "${evidence_args[@]}"
"${tool[@]}" verify --config "$candidate_config" "${evidence_args[@]}"
```

Pre-upgrade converts source unit IDs and ledger quantities together, resolves legacy unit constraints, and removes the obsolete pending-source SQL view before Odoo changes the registry. Post-upgrade assigns stable receipt keys to documented outstanding invoices. Each phase and its completion record share a PostgreSQL transaction. An interrupted phase rolls back. Repeating a committed phase reports zero additional work. Verification checks document and movement identities, quantities, stock per batch and store, cost inputs, invoice and notice amounts, tax links, claims and posted balances. Inspect the generated differences file before opening the fixture.

To rehearse rollback, stop the fixture applications, restore the fixture dump into the same isolated fixture database, load the old registry, and capture again using a fresh directory. Use `compare-backup --run "$capture" --backup-run "$restored_capture"` to compare the two captures. After recreating a database, subsequent conversion uses the restored capture and its own run ID.

## Branch purchase receipts

On the central candidate, install `ab_central_sync` with its manifest dependencies and keep migrate's `ab_purchase` installed. The central purchase service uses migrate's accounting models. On branch19, install or upgrade `ab_sales` and `ab_branch_sync`. No purchase addon is required on the branch.

Assign a dedicated Inventory Writer account as the replica's **Purchase receipt API user** on central. Set the authenticated branch connection and enroll its allowed sales stores. Give the receiving employee the **Purchase Receiver** role and assign their Inventory Stores. Sales managers can inspect receipts within the enrolled replica. Approval requires receiver access to the selected store.

After central sends an invoice, open **Sales → Purchase Receipts** on the branch, refresh, inspect its items and batches, and confirm physical receipt. The local operation journal retains the approval during a connection failure. The branch marks the receipt received after central accepts it. Retry uses the same token. A changed invoice revision must be refreshed and reviewed again.

## Historical cutover

Historical cutover remains deferred. Reconciliation requires signed physical counts or an approved E-Plus store-and-batch export at a single cutoff, dated package mappings, and the outstanding purchase receipt and return register. Missing lines, conflicting notices, unresolved partial quantities within a line, zero movements, and historical return availability need disposition before a production conversion can be implemented and timed. Synthetic rehearsal timings measure only the fixtures.

### Preview a branch-approved historical capture

Use this read-only rehearsal when the branch explicitly accepts the movements in an identified legacy capture. Make a fresh `prepare` capture under the legacy registry first. The preview checks the original movement file, its row count and checksum, the database identity, and all datasets in the fresh capture. New documents can be included in the fresh capture when the approved movement set still matches exactly.

```bash
python tools/migrate19_purchase_inventory.py approved-preview \
  --database "$central_db" --config "$central_config" --run "$fresh_capture" \
  --approved-run "$approved_capture" --approved-run-id "$approved_uuid" \
  --store-code "$store_code" --branch-database "$branch_db" --branch-config "$branch_config"
```

The selected store report shows signed quantities as recorded on each source, its legacy package and its current smallest-unit factor. A separate comparison of boxed receipts across central shows whether each recorded quantity matches the document box count or the count scaled by the product's current factor. Historical package changes can affect that comparison. The negative-stock trace lists the original receipt, opening or notice line behind each movement. Missing purchase lines are listed with their journal status and any movements for the same source elsewhere. A posted journal alone cannot establish receipt.

The optional branch database comparison uses its own read-only transaction. It matches the store by code and external identifier, matches cached products against central identifiers, and checks any cached batch against the central product, expiry, and movement store. The cache observation has its own timing and provenance. Approving a movement supplies its disposition only. Opening quantities for stores outside the movement history and ambiguous package scales need separate evidence.

Reports are written to a new private directory under the fresh capture. Exit code 2 indicates a failed check or a blocked reconciliation. A successful preview is diagnostic only. The standalone write phases remain limited to the documented synthetic fixture.

### Seed the store 29 development opening

Use `migrate19_seed_opening.py` on the legacy development copy to create a test opening from the local branch cache. Take a PostgreSQL backup and a legacy capture before posting. Set `PYTHONPATH` to the Odoo server directory and use its Python environment.

```bash
seed=(python tools/migrate19_seed_opening.py)
common=(--config "$central_config" --run "$private_opening_dir")
"${seed[@]}" prepare "${common[@]}" --baseline "$pre_opening_capture" \
  --branch-config "$branch_config" --test-expiry "$synthetic_expiry"
"${seed[@]}" post "${common[@]}"
"${seed[@]}" post "${common[@]}" --execute
"${seed[@]}" post "${common[@]}" --execute
"${seed[@]}" audit "${common[@]}" --baseline "$pre_opening_capture"
```

Preparation records each positive store balance, its product, package factor, test quantity and rounding decision. The test convention uses the closest positive whole legacy smallest unit and resolves half-unit ties upward. A fresh opening source per product receives the explicit test expiry, central master prices and the opening form's zero-rate tax. The local branch cache remains the evidence for the displayed quantity only.

Posting uses the standard opening form's submit action and saves the new movements through the legacy status actions in one transaction. A stable external ID identifies the opening on retries. The audit checks the saved quantity and source per product and compares all historical capture datasets after excluding the exact opening records. Keep the pre-opening capture, the seed manifest, both CSV reports and the database backup together outside Git. Treat the signed physical count and outstanding receipt register as a separate production cutover input.

### Activate the seeded store on the development copy

This procedure applies to store 29 after the legacy opening has been saved. Keep the branch and central idle during capture and activation. Keep the database dump, captures, activation manifest, private reports and connection settings outside Git. Record the API login that owns the key already used by the branch. The branch Purchase Receiver is a separate local account and must have an explicit assignment to the store.

1. Take a fresh post-opening capture and PostgreSQL backup. Keep the pre-opening capture and seed evidence as well.
2. Load the store-aware code with a targeted central upgrade of `ab_stock_integration,ab_sales_inventory,ab_central_sync,ab_purchase,ab_purchase_ob`. Upgrade `ab_sales,ab_branch_sync` on the branch. These versions retain the existing unit fields. The global pre-upgrade unit conversion applies only to the separate full-conversion rehearsal.
3. Prepare the store-specific package map and opening. Run the preview, rehearse in one rolled-back transaction, execute once and repeat. The repeat must report zero changes.
4. Use **Connect to Central** on the branch. Run verification after the full snapshot completes. The report compares each source on central and branch and identifies held products. Any difference produces a failing exit status and a batch-level entry in `verification.json`.
5. Submit a test purchase, confirm from **Sales → Purchase Receipts**, retry the same receipt and post a supplier credit notice. Reconnect and verify again. For rollback before accepting additional business, stop both services, restore the matching code and database backups, and reconnect the branch with its matching pre-cutover settings and cache. Preserve any transactions accepted since the backup for reconciliation.

```bash
pilot=(python tools/migrate19_store_native.py)
common=(--config "$central_config" --branch-config "$branch_config" --run "$private_activation_dir")
receipt=(--replica-serial "$replica_serial" --writer "$receipt_api_login")
"${pilot[@]}" prepare "${common[@]}" --seed "$private_opening_dir" --capture "$post_opening_capture"
"${pilot[@]}" apply "${common[@]}" "${receipt[@]}"
"${pilot[@]}" apply "${common[@]}" "${receipt[@]}" --rehearse
"${pilot[@]}" apply "${common[@]}" "${receipt[@]}" --execute
"${pilot[@]}" apply "${common[@]}" "${receipt[@]}" --execute
# Complete Connect to Central in the branch before comparing the cached batches.
"${pilot[@]}" verify "${common[@]}" --seed "$private_opening_dir"
```

The seeded opening uses branch cache quantities, central master prices and the rehearsal expiry. A production opening requires dated physical balances and batch evidence. A production maintenance window also requires a timed restore on representative data.
