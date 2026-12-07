# Central tables without a confirmed addon owner

After the 7 December 2026 cleanup, 18 reviewed tables remain in `erp19` without a confirmed local addon owner. At reinspection, 8 contained rows and 10 were empty. PostgreSQL records incoming foreign keys or dependent views for 3 of these tables.

The CSV replication checkpoint and accounting repair ledger both contain records. All three historical unit fields in `ab_product` still contain references to `ab_uom`, which itself references `ab_uom_type`.

[Schema registry](central-schema.md) · [Interactive ownership review](central-schema.html#ownership)

<a id="review-index"></a>

## Table index

Incoming FKs count constraints that reference the table. The last column counts views that read it.

| Table | Rows at inspection | Incoming FKs | Dependent views |
|---|---|---:|---:|
| [`csv_replication.checkpoint`](#review-csv-replication-checkpoint) | Populated | 0 | 0 |
| [`database_repairs.completed`](#review-database-repairs-completed) | Populated | 0 | 0 |
| [`public.ab_central_sync_operation`](#review-public-ab-central-sync-operation) | Populated | 0 | 0 |
| [`public.ab_contract_product_origin`](#review-public-ab-contract-product-origin) | Empty | 0 | 0 |
| [`public.ab_employee_access_sales_pos_session`](#review-public-ab-employee-access-sales-pos-session) | Populated | 0 | 0 |
| [`public.ab_inventory_rollout`](#review-public-ab-inventory-rollout) | Empty | 1 | 0 |
| [`public.ab_odoo_sync_upload_source`](#review-public-ab-odoo-sync-upload-source) | Populated | 0 | 0 |
| [`public.ab_sales_backend`](#review-public-ab-sales-backend) | Populated | 0 | 0 |
| [`public.ab_sales_inventory`](#review-public-ab-sales-inventory) | Empty | 0 | 0 |
| [`public.ab_sales_native_cash_balance`](#review-public-ab-sales-native-cash-balance) | Empty | 0 | 0 |
| [`public.ab_sales_native_payment`](#review-public-ab-sales-native-payment) | Empty | 0 | 0 |
| [`public.ab_sales_per_day`](#review-public-ab-sales-per-day) | Empty | 0 | 0 |
| [`public.ab_sales_pos_api`](#review-public-ab-sales-pos-api) | Empty | 0 | 0 |
| [`public.ab_sales_ui_api`](#review-public-ab-sales-ui-api) | Empty | 0 | 0 |
| [`public.ab_store_native_ledger`](#review-public-ab-store-native-ledger) | Empty | 0 | 0 |
| [`public.ab_store_native_package`](#review-public-ab-store-native-package) | Empty | 0 | 0 |
| [`public.ab_uom`](#review-public-ab-uom) | Populated | 3 | 0 |
| [`public.ab_uom_type`](#review-public-ab-uom-type) | Populated | 1 | 0 |

## Evidence and scope

- PostgreSQL catalogs and the Odoo registry were inspected on 7 December 2026 at 11:02 UTC. Row presence and scheduled jobs were checked at 11:06 UTC. Source references use paths relative to custom-addons at `dev-migrate19@7facbc01d0` unless an earlier Git revision or the other deployment is named. Branch declarations refer to `branch19@cb5f67a567`.
- The ownership check matched physical tables to concrete Odoo models, many-to-many fields and relation metadata. A declaration on another deployment or in an older revision establishes a known use of the table. Its original local creator may still be unknown.
- The index counts incoming foreign keys and directly dependent PostgreSQL views, including self-references. Empty tables can still support a view. External dependencies can block an ordinary table drop. A 0 / 0 entry still needs review for application, script and audit use.
- Source checks covered literal names in tracked custom addon and tool code. No user triggers were attached to the reviewed tables. No stored window action or UI view targeted the exact public model names. External consumers, generated SQL and indirect calls may escape these checks.
- Central’s installed cashier addon imports wallet, handover, journal and journal-receiver models. References in older cashier API and native-inventory files establish historical paths. The deployed list of models is in `ab_sales_cashier/models/__init__.py:1`.
- Physical object names, row presence and dependencies were rechecked after cleanup on 7 December 2026. Odoo model and source declarations retain the earlier capture described above.

<a id="review-csv-replication-checkpoint"></a>

### `csv_replication.checkpoint`

Stores the CSV replication controller’s current run state and archived checkpoints. The controller uses them to recognize a resumable run and carry forward constraint and mapping evidence.

- **Ownership evidence.** The CSV replication utility creates this table explicitly in its own schema.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `name`, `value`.
- **Source references.** The CSV controller creates the table, reads and upserts the current state, and archives previous runs. The repair tools read the saved constraints and XML-ID mapping evidence. `tools/accounting_migration/csv_replicator.py:32`, `tools/accounting_migration/csv_replicator.py:42`, `tools/accounting_migration/csv_replicator.py:63`, `tools/accounting_migration/repair_audit.py:68`, `tools/accounting_migration/repair_xmlids.py:57`.
- **Refactoring impact.** Keep while resume, audit or XML-ID reconstruction may be needed. Removing this populated table alone leaves the schema in place and breaks the controller’s read of its state.

[Table index](#review-index) · [SQL columns](central-schema.md#table-csv_replication.checkpoint)

<a id="review-database-repairs-completed"></a>

### `database_repairs.completed`

Stores one receipt per repair run and operation. The JSON record documents the repair committed by the accounting migration utility.

- **Ownership evidence.** The accounting migration repair utility creates this audit table explicitly in its own schema.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `run_id`, `operation`, `record`.
- **Source references.** The repair utility creates the ledger and inserts a receipt as part of a repair transaction. `tools/accounting_migration/database_repair.py:81`, `tools/accounting_migration/database_repair.py:89`.
- **Refactoring impact.** Removal would erase existing repair evidence. Recreating the table on the next repair would create an empty ledger. Check audit and recovery needs against the archived repair results.

[Table index](#review-index) · [SQL columns](central-schema.md#table-database_repairs.completed)

<a id="review-public-ab-central-sync-operation"></a>

### `public.ab_central_sync_operation`

Tracks store-scoped sync operations, their tokens, document references, direction, payload, attempts, state and reconciliation evidence.

- **Ownership evidence.** An earlier revision of `ab_central_sync_native` declares this model at `1d302b49:ab_central_sync_native/models/operation.py:20`. The model is missing from the central registry.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `store_id`, `serial`, `attempts`, `document_id`, `resolved_by_id`, `token`.
- **Source references.** The seed finalizer asks this model for the central role. Old cashier code guards its lookup with a registry check. Neither reference proves a running central queue worker. `tools/finalize_inventory_seed.py:20`, `ab_sales_cashier/models/ab_sales_cashier_api.py:27`.
- **Refactoring impact.** Central has operation records. Preserve replay and reconciliation evidence and reconcile outstanding operations with their destination documents before any queue retirement.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_central_sync_operation)

<a id="review-public-ab-contract-product-origin"></a>

### `public.ab_contract_product_origin`

Associates a contract with a product card and a discount percentage. The branch model checks that the rule is compatible with the contract’s promotion settings.

- **Ownership evidence.** Branch maps this table to the persistent model `ab_contract_product_origin` in `ab_sales_contract`. The addon is outside the installed set on central. Branch declaration at `ab_sales_contract/models/ab_contract_product_origin.py:4`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `contract_id`, `product_card_id`, `discount`.
- **Source references.** The uninstalled `ab_sales_contract` addon declares this model and searches it when validating promotions. `ab_sales_contract/models/ab_contract_product_origin.py:5`, `ab_sales_contract/models/ab_contract.py:36`.
- **Refactoring impact.** Retiring the central copy would remove storage for locally imported contract discounts. Confirm that central contract imports and pricing rules target their intended model.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_contract_product_origin)

<a id="review-public-ab-employee-access-sales-pos-session"></a>

### `public.ab_employee_access_sales_pos_session`

Holds employee POS login sessions, device and store scope, lifecycle timestamps and links to shifts.

- **Ownership evidence.** Branch maps this table to the persistent model `ab_employee_access_sales_pos_session` in `ab_employee_access_sales`. The addon is outside the installed set on central. Branch declaration at `ab_employee_access_sales/models/ab_employee_access_sales_pos_session.py:6`.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `employee_id`, `profile_id`, `role_id`, `shift_id`, `service_user_id`, `store_id`.
- **Source references.** Old cashier code checks the registry before looking up a session. The business-cycle verification script explicitly creates a test session. `ab_sales_cashier/models/native_inventory.py:199`, `tools/api_cycle/verify_business_cycle.py:63`.
- **Refactoring impact.** Central still has session rows and its operation log references the table. Preserve session-to-audit links and verify the retirement of the historical session workflow.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_employee_access_sales_pos_session)

<a id="review-public-ab-inventory-rollout"></a>

### `public.ab_inventory_rollout`

Tracks the store and replica being moved to native inventory, along with opening-stock evidence, approvals and discrepancies.

- **Ownership evidence.** An earlier revision of `ab_central_sync_native` declares this model at `1d302b49:ab_central_sync_native/models/rollout.py:16`. The model is missing from the central registry.
- **Database evidence.** Empty. Incoming FK from `ab_store_native_ledger.rollout_id`. Columns include `store_id`, `replica_id`, `writer_id`, `origin`, `approval`, `ticket`.
- **Source references.** The opening-stock finalizer calls the historical model to finish each store’s seed. The call requires that model to be loaded. `tools/finalize_inventory_seed.py:30`.
- **Refactoring impact.** The store ledger references the rollout even though the rollout table was empty at inspection. Resolve the ledger relationship and confirm that opening-stock finalization has finished.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_inventory_rollout)

<a id="review-public-ab-odoo-sync-upload-source"></a>

### `public.ab_odoo_sync_upload_source`

Lists the model names eligible for upload and whether each entry is active. These rows configure what to upload. The queued operations live elsewhere.

- **Ownership evidence.** The retained `ir.model` XML ID belongs to `ab_odoo_sync_upload`. The upload addons are outside the installed set. The branch checkout at the reviewed revision declares the model at `ab_odoo_sync_upload/models/ab_odoo_sync_upload_source.py:19`.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `model_name`, `active`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** Preserve the configured model selection and verify it before an addon reinstall or a sync cutover.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_odoo_sync_upload_source)

<a id="review-public-ab-sales-backend"></a>

### `public.ab_sales_backend`

Selects a store’s sales backend, including the historical choice between an external sales system and native inventory.

- **Ownership evidence.** An earlier revision of `ab_sales_inventory` declares this model at `1d302b49:ab_sales_inventory/models/backend.py:46`. The model is missing from the central registry.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `store_id`, `backend`.
- **Source references.** Old cashier code reads the store’s backend. The store migration tool looks up the backend model and the cycle verification script creates a test setting. `ab_sales_cashier/models/native_inventory.py:18`, `tools/migrate19_store_native.py:171`, `tools/api_cycle/verify_business_cycle.py:19`.
- **Refactoring impact.** Central has stored backend choices. Preserve them and compare them with the current per-store configuration before retiring the old routing table.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_backend)

<a id="review-public-ab-sales-inventory"></a>

### `public.ab_sales_inventory`

Stores the last synchronized stock balance and price for a product at a store. Its central SQL view still reads this table.

- **Ownership evidence.** Branch maps this table to the persistent model `ab_sales_inventory` in `ab_sales`. Central loads a different implementation of that addon. Branch declaration at `ab_sales/models/ab_sales_inventory.py:4`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `product_eplus_serial`, `product_id`, `store_id`, `product_code`, `last_sync_at`, `balance`.
- **Source references.** The opening-stock and preview tools read this table via SQL. The uninstalled sales-lead addon also looks up the model. The identically named entry in central’s sales manifest is an addon exclusion. `tools/migrate19_seed_opening.py:56`, `tools/migrate19_approved_preview.py:111`, `ab_sales_lead/models/ab_sales_lead.py:224`, `ab_sales/__manifest__.py:15`.
- **Refactoring impact.** Keep the table while the reporting view depends on it. Repoint and validate the view and the opening-stock tools against the intended inventory source before retirement.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_inventory)

<a id="review-public-ab-sales-native-cash-balance"></a>

### `public.ab_sales_native_cash_balance`

Stores a native cash balance per store, company and cashier.

- **Ownership evidence.** An earlier revision of `ab_sales_inventory` declares this model at `1d302b49:ab_sales_inventory/models/backend.py:221`. The model is missing from the central registry.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `store_id`, `company_id`, `cashier_id`, `amount`.
- **Source references.** Old cashier code searches for the cashier balance. The native-inventory Python file is outside the deployed model import list. `ab_sales_cashier/models/native_inventory.py:121`, `ab_sales_cashier/models/__init__.py:1`.
- **Refactoring impact.** Verify that opening balances and reconciliations use the current treasury records before retiring the old balance schema.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_native_cash_balance)

<a id="review-public-ab-sales-native-payment"></a>

### `public.ab_sales_native_payment`

Stores native payments and refunds with their operation keys, documents, cashiers, amounts and resulting balances.

- **Ownership evidence.** An earlier revision of `ab_sales_inventory` declares this model at `1d302b49:ab_sales_inventory/models/backend.py:145`. The model is missing from the central registry.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `store_id`, `company_id`, `cashier_id`, `employee_id`, `sale_id`, `return_id`.
- **Source references.** Old cashier methods invoke settlement for sales and returns. The business-cycle script checks the resulting payment and refund amounts. `ab_sales_cashier/models/native_inventory.py:137`, `ab_sales_cashier/models/native_inventory.py:149`, `tools/api_cycle/verify_business_cycle.py:88`.
- **Refactoring impact.** Check where settlement history and duplicate-payment protection are maintained before retiring the old schema.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_native_payment)

<a id="review-public-ab-sales-per-day"></a>

### `public.ab_sales_per_day`

Stores daily sales quantities by store and product, including the external item identifier and last synchronization time.

- **Ownership evidence.** Branch maps this table to the persistent model `ab_sales_per_day` in `ab_sales`. Central loads a different implementation of that addon. Branch declaration at `ab_sales/models/ab_sales_per_day.py:4`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `store_id`, `product_eplus_serial`, `product_id`, `sale_date`, `sales_qty`, `sync_at`.
- **Source references.** The uninstalled sales-lead addon looks up daily sales via the ORM. `ab_sales_lead/models/ab_sales_lead.py:242`.
- **Refactoring impact.** Identify the dataset used by central sales reporting and verify the scope of any backfill before retiring the old daily totals schema.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_per_day)

<a id="review-public-ab-sales-pos-api"></a>

### `public.ab_sales_pos_api`

Backed the transient service that handles POS requests in the branch application. The central table contains only Odoo identity and audit columns.

- **Ownership evidence.** Branch maps this table to the transient model `ab_sales_pos_api` in `ab_sales`. Central loads a different implementation of that addon. Branch declaration at `ab_sales/models/ab_sales_pos_api.py:9`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Only identity and audit columns.
- **Source references.** The uninstalled channel and promotion addons extend the model. The promotion client calls its RPC method. `ab_sales_channel/models/ab_sales_pos_api.py:5`, `ab_sales_promo/models/ab_sales_pos_api_promo.py:11`, `ab_sales_promo/static/src/pos/pos_action_promo_net_patch.js:99`.
- **Refactoring impact.** Check client RPC targets and the addons that extend the POS service. Keeping the bare SQL table alone cannot provide the service methods.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_pos_api)

<a id="review-public-ab-sales-ui-api"></a>

### `public.ab_sales_ui_api`

Backed the transient POS UI service, including receipt printing and printer preference methods used by cashier clients. Central has only identity and audit columns.

- **Ownership evidence.** Branch maps this table to the transient model `ab_sales_ui_api` in `ab_sales`. Central loads a different implementation of that addon. Branch declaration at `ab_sales/models/ab_sales_ui_api.py:23`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Only identity and audit columns.
- **Source references.** Old cashier Python checks for the model before fetching printer settings. Old cashier JavaScript calls its print methods. The deployed cashier manifest does not load that client bundle. `ab_sales_cashier/models/ab_sales_cashier_api.py:129`, `ab_sales_cashier/static/src/cashier/cashier_action.js:1430`, `ab_sales_cashier/__manifest__.py:1`.
- **Refactoring impact.** Verify the print client and its RPC endpoint before retiring compatibility code. A model-name call does not itself read rows from this table.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_sales_ui_api)

<a id="review-public-ab-store-native-ledger"></a>

### `public.ab_store_native_ledger`

Registers the origin and starting serial for a store’s native inventory stream, alongside rollout and replica identifiers.

- **Ownership evidence.** An earlier revision of `ab_central_sync_native` declares this model at `1d302b49:ab_central_sync_native/models/store_ledger.py:31`. The model is missing from the central registry.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `store_id`, `start_serial`, `origin`, `rollout_id`, `live_replica_id`.
- **Source references.** The store migration tool creates the ledger record through the ORM and later reads the list of stores through SQL. `tools/migrate19_store_native.py:167`, `tools/migrate19_store_native.py:271`.
- **Refactoring impact.** Check that migration and verification tools have finished using the store list and that the origin and serial mapping can be recovered.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_store_native_ledger)

<a id="review-public-ab-store-native-package"></a>

### `public.ab_store_native_package`

Stores per-store product package conversions, including large and reference units, the conversion factor and small units per box.

- **Ownership evidence.** An earlier revision of `ab_central_sync_native` declares this model at `1d302b49:ab_central_sync_native/models/store_ledger.py:43`. The model is missing from the central registry.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `store_id`, `product_id`, `large_unit_id`, `reference_id`, `small_per_box`, `large_factor`.
- **Source references.** The store migration inserts conversions through SQL and reads them back. The product-unit migration includes this table when computing and verifying evidence hashes. `tools/migrate19_store_native.py:164`, `tools/migrate19_store_native.py:260`, `tools/migrate19_product_units.py:46`.
- **Refactoring impact.** The migration tools reference the table even when it is empty. Verify the packaging evidence and the inventory conversion checks before retiring the schema.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_store_native_package)

<a id="review-public-ab-uom"></a>

### `public.ab_uom`

Defines historical large, medium and small product units. The size and number of pieces per box identify the old unit used by product records and the conversion script.

- **Ownership evidence.** An earlier revision of `ab_product` declares this model at `43af8349:ab_product/models/ab_uom.py:6`. The model is missing from both registries.
- **Database evidence.** Populated. Incoming FKs from `ab_product.unit_l_id`, `ab_product.unit_m_id`, `ab_product.unit_s_id`. All three product foreign keys specify `ON DELETE RESTRICT` for unit rows. Columns include `type_id`, `unit_no`, `unit_size`.
- **Source references.** The product-unit converter reads the old units and copies them into its evidence schema during apply. The purchase and opening-stock tools also read them. The replication implementation requests this model by name. `tools/migrate19_product_units.py:27`, `tools/migrate19_purchase_inventory.py:26`, `tools/migrate19_seed_opening.py:58`, `ab_odoo_replication/models/ab_odoo_replication_run.py:36`.
- **Refactoring impact.** Keep the table. Each of the three product unit columns contains a non-null reference. Migrate those references and verify conversion factors against historical inventory and purchase units before retirement.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_uom)

<a id="review-public-ab-uom-type"></a>

### `public.ab_uom_type`

Names the types used by historical product units. The unit conversion query also reads these names when resolving historical product/unit pairs.

- **Ownership evidence.** An earlier revision of `ab_product` declares this model at `43af8349:ab_product/models/ab_uom.py:76`. The model is missing from both registries.
- **Database evidence.** Populated. Incoming FK from `ab_uom.type_id`. Columns include `name`.
- **Source references.** The product-unit converter joins these types and copies them into its evidence schema during apply. The purchase migration reads type names and the replication implementation requests the model. `tools/migrate19_product_units.py:27`, `tools/migrate19_purchase_inventory.py:27`, `ab_odoo_replication/models/ab_odoo_replication_run.py:35`.
- **Refactoring impact.** Keep the lookup with `ab_uom`. Reconcile the type IDs and names used for conversion before considering removal.

[Table index](#review-index) · [SQL columns](central-schema.md#table-public.ab_uom_type)
