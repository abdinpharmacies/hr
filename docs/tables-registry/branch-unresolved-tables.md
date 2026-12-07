# Branch tables without a confirmed addon owner

The 7 December 2026 audit found 16 permanent tables in `abdin_replica19` without a confirmed local addon owner. At inspection, 5 contained rows and 11 were empty. PostgreSQL recorded incoming foreign keys or dependent views for 8 of these tables.

The HR history and staffing-needs views read tables in this list, including the populated job-assignment table `ab_hr_job_occupied`. All three historical unit fields in `ab_product` still contain references to `ab_uom`, which itself references `ab_uom_type`.

[Schema registry](branch-schema.md) · [Interactive ownership review](branch-schema.html#ownership)

<a id="review-index"></a>

## Table index

Incoming FKs count constraints that reference the table. The last column counts views that read it.

| Table | Rows at inspection | Incoming FKs | Dependent views |
|---|---|---:|---:|
| [`public.ab_contracts`](#review-public-ab-contracts) | Empty | 0 | 0 |
| [`public.ab_hr_emp_doc`](#review-public-ab-hr-emp-doc) | Empty | 1 | 0 |
| [`public.ab_hr_emp_doc_status`](#review-public-ab-hr-emp-doc-status) | Empty | 0 | 0 |
| [`public.ab_hr_emp_history`](#review-public-ab-hr-emp-history) | Empty | 1 | 1 |
| [`public.ab_hr_exclusion_reason`](#review-public-ab-hr-exclusion-reason) | Empty | 1 | 0 |
| [`public.ab_hr_history_action_type`](#review-public-ab-hr-history-action-type) | Empty | 1 | 1 |
| [`public.ab_hr_insurance_info`](#review-public-ab-hr-insurance-info) | Empty | 0 | 0 |
| [`public.ab_hr_job_occupied`](#review-public-ab-hr-job-occupied) | Populated | 1 | 2 |
| [`public.ab_hr_job_wizard`](#review-public-ab-hr-job-wizard) | Empty | 0 | 0 |
| [`public.ab_hr_manpower`](#review-public-ab-hr-manpower) | Empty | 0 | 1 |
| [`public.ab_hr_paper_effect`](#review-public-ab-hr-paper-effect) | Empty | 0 | 0 |
| [`public.ab_hr_region`](#review-public-ab-hr-region) | Populated | 0 | 0 |
| [`public.ab_odoo_sync_upload_source`](#review-public-ab-odoo-sync-upload-source) | Populated | 0 | 0 |
| [`public.ab_sales_per_day_sync_wizard`](#review-public-ab-sales-per-day-sync-wizard) | Empty | 0 | 0 |
| [`public.ab_uom`](#review-public-ab-uom) | Populated | 3 | 0 |
| [`public.ab_uom_type`](#review-public-ab-uom-type) | Populated | 1 | 0 |

## Evidence and scope

- PostgreSQL catalogs and the Odoo registry were inspected on 7 December 2026 at 11:02 UTC. Row presence and scheduled jobs were checked at 11:06 UTC. Source references use paths relative to custom-addons at `branch19@cb5f67a567` unless an earlier Git revision or the other deployment is named. Central declarations refer to `dev-migrate19@7facbc01d0`.
- The ownership check matched physical tables to concrete Odoo models, many-to-many fields and relation metadata. A declaration on another deployment or in an older revision establishes a known use of the table. Its original local creator may still be unknown.
- The index counts incoming foreign keys and directly dependent PostgreSQL views, including self-references. Empty tables can still support a view. External dependencies can block an ordinary table drop. A 0 / 0 entry still needs review for application, script and audit use.
- Source checks covered literal names in tracked custom addon and tool code. No user triggers were attached to the reviewed tables. No stored window action or UI view targeted the exact public model names. External consumers, generated SQL and indirect calls may escape these checks.

<a id="review-public-ab-contracts"></a>

### `public.ab_contracts`

Holds named contract entries. The only business column is `name`. The current Odoo contract model maps to `public.ab_contract`. The relationship between the two tables is unknown.

- **Ownership evidence.** Neither deployment maps the plural name. The saved metadata, deployed name search and sampled addon history provide no declaration for it. Its original creator remains unknown.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `name`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** Removing the plural table would remove the named lookup if an older import still targets it. Check legacy contract imports and their table aliases before retiring it.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_contracts)

<a id="review-public-ab-hr-emp-doc"></a>

### `public.ab_hr_emp_doc`

Defines employment document types that can be required for an employee’s HR file.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_emp_doc` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/hris.py:57`.
- **Database evidence.** Empty. Incoming FK from `ab_hr_emp_doc_status.emp_doc_id`. Columns include `name`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** The document-status relation still references the catalog. Review document requirements and their status records together before changing branch HR storage.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_emp_doc)

<a id="review-public-ab-hr-emp-doc-status"></a>

### `public.ab_hr_emp_doc_status`

Tracks a document for an employee, including its status, receipt and expiry dates and any exclusion reason.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_emp_doc_status` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/hris.py:7`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `employee_id`, `emp_doc_id`, `exclusion_reason_id`, `status`, `received_date`, `expiry_date`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** Verify the destination of branch document tracking and retention reports. This table links the document and reason catalogs.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_emp_doc_status)

<a id="review-public-ab-hr-emp-history"></a>

### `public.ab_hr_emp_history`

Records dated changes to an employee’s job, workplace or territory and whether the change was applied.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_emp_history` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/history.py:7`.
- **Database evidence.** Empty. Incoming FK from `ab_hr_emp_history.alt_job_id` (self-reference). Dependent view `public.ab_hr_history_report`. Columns include `employee_id`, `job_id`, `action_type`, `old_workplace`, `old_job_title`, `new_workplace`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** The HR history view reads this table, and history rows can reference another history row. Preserve the view and the ability to trace related assignments.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_emp_history)

<a id="review-public-ab-hr-exclusion-reason"></a>

### `public.ab_hr_exclusion_reason`

Lists the reasons an employee document requirement can be waived.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_exclusion_reason` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/hris.py:90`.
- **Database evidence.** Empty. Incoming FK from `ab_hr_emp_doc_status.exclusion_reason_id`. Columns include `name`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** The branch document-status table still has a foreign key to this lookup. Preserve the meaning of exemption codes when refactoring document tracking.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_exclusion_reason)

<a id="review-public-ab-hr-history-action-type"></a>

### `public.ab_hr_history_action_type`

Defines HR movement types and their rules for dates, permitted roles and impact on staffing.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_history_action_type` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/history_type.py:7`.
- **Database evidence.** Empty. Incoming FK from `ab_hr_emp_history.action_type`. Dependent view `public.ab_hr_history_report`. Columns include `allowed_delay`, `name`, `type`, `action_date_type`, `manpower_effect_type`, `invisible_job_title`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** The history table and history report use these definitions. Preserve the interpretation of HR actions when moving the history report.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_history_action_type)

<a id="review-public-ab-hr-insurance-info"></a>

### `public.ab_hr_insurance_info`

Stores employee insurance enrollment, branch, policy number, dates, contribution and status.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_insurance_info` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/hris.py:123`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `employee_id`, `insurance_type`, `insurance_branch`, `insurance_no`, `insurance_start`, `insurance_end`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** Confirm where branch insurance reporting and enrollment imports are maintained before retiring this schema.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_insurance_info)

<a id="review-public-ab-hr-job-occupied"></a>

### `public.ab_hr_job_occupied`

Records which employee occupies a job, with workplace, employment dates and whether it is their main assignment.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_job_occupied` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/ab_hr_job_occupied.py:10`.
- **Database evidence.** Populated. Incoming FK from `ab_hr_emp_history.job_id`. Dependent views `public.ab_hr_history_report`, `public.ab_hr_manpower_need`. Columns include `employee_id`, `job_id`, `workplace`, `job_manager_id`, `job_status`, `territory`.
- **Source references.** The replication runner and sales replication job definition request this model. `ab_odoo_replication/models/ab_odoo_replication_run.py:22`, `ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml:63`. Stored replication jobs that name this model were disabled (cron IDs 16, 53).
- **Refactoring impact.** Branch assignments are present. Both the history and staffing-needs views depend on them. Reconcile job assignments and validate both reports before refactoring.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_job_occupied)

<a id="review-public-ab-hr-job-wizard"></a>

### `public.ab_hr_job_wizard`

Central uses a transient form to enter employee job changes. The branch table has only a name and audit fields, so it cannot store central’s full job-change form.

- **Ownership evidence.** Central maps this table to the transient model `ab_hr_job_wizard` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/job_wizard.py:6`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `name`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** Verify older branch job actions and imports before assigning any meaning to the branch name field.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_job_wizard)

<a id="review-public-ab-hr-manpower"></a>

### `public.ab_hr_manpower`

Stores required staffing by workplace, job title and territory, used to compare staffing requirements with occupied positions.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_manpower` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/manpower.py:9`.
- **Database evidence.** Empty. Dependent view `public.ab_hr_manpower_need`. Columns include `workplace`, `job_title`, `op_manpower`, `territory`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** The staffing-needs view still reads this table even when no requirements are recorded. Verify the replacement source of staffing targets and its effect on the report.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_manpower)

<a id="review-public-ab-hr-paper-effect"></a>

### `public.ab_hr_paper_effect`

Stores an HR note, a link to supporting paperwork, the due month and whether the change has been applied. Central restricts changes to applied records.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_paper_effect` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/hris.py:168`.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `name`, `attached_link`, `due_month`, `is_applied`, `active`.
- **Source references.** No exact-name hit in the deployed custom source search.
- **Refactoring impact.** Check where branch paperwork and payroll application status are retained, including any attachments keyed by model and record.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_paper_effect)

<a id="review-public-ab-hr-region"></a>

### `public.ab_hr_region`

Names the HR regions used in assignments and replication configuration.

- **Ownership evidence.** Central maps this table to the persistent model `ab_hr_region` in `ab_hr`. Branch loads a different implementation of that addon. Central declaration at `ab_hr/models/ab_hr_region.py:6`.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `name`.
- **Source references.** The replication runner and sales replication job definition request this model. `ab_odoo_replication/models/ab_odoo_replication_run.py:18`, `ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml:59`. Stored replication jobs that name this model were disabled (cron IDs 16, 53, 58).
- **Refactoring impact.** Branch contains region rows. Verify the mapping between branch region IDs, central HR regions and replication settings before retiring them.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_hr_region)

<a id="review-public-ab-odoo-sync-upload-source"></a>

### `public.ab_odoo_sync_upload_source`

Lists the model names eligible for upload and whether each entry is active. These rows configure what to upload. The queued operations live elsewhere.

- **Ownership evidence.** The retained `ir.model` XML IDs name `ab_odoo_sync_upload` and `ab_sales_odoo_sync_upload`. The upload addons are outside the installed set. The branch checkout at the reviewed revision declares the model at `ab_odoo_sync_upload/models/ab_odoo_sync_upload_source.py:19`.
- **Database evidence.** Populated. No incoming FK or dependent view found. Columns include `model_name`, `active`.
- **Source references.** The branch configuration script requires and upserts the upload-source model. The uninstalled upload addon declares it, reads the table directly, and uses its configuration in the outbox. `ab_odoo_sync/scripts/configure_sync.py:178`, `ab_odoo_sync_upload/models/ab_odoo_sync_upload_source.py:19`, `ab_odoo_sync_upload/models/ab_odoo_sync_upload_source.py:135`, `ab_odoo_sync_upload/models/ab_odoo_sync_outbox.py:82`.
- **Refactoring impact.** Preserve the configured model selection and verify it before an addon reinstall or a sync cutover.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_odoo_sync_upload_source)

<a id="review-public-ab-sales-per-day-sync-wizard"></a>

### `public.ab_sales_per_day_sync_wizard`

Stores the date range and the option to refresh already synchronized days for a daily-sales backfill. Its historical Odoo class is transient.

- **Ownership evidence.** An earlier revision of `ab_sales` declares this model at `961d2235:ab_sales/models/ab_sales_per_day_sync_wizard.py:9`. The model is missing from both registries.
- **Database evidence.** Empty. No incoming FK or dependent view found. Columns include `date_from`, `date_to`, `force_resync`.
- **Source references.** The tracked daily-sales tests create the wizard and exercise its model. The references found are confined to the test suite. `ab_sales/tests/test_sales_per_day.py:146`.
- **Refactoring impact.** The branch table is empty. Check manual backfill entry points and scheduled jobs separately from the daily totals and run-state tables.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_sales_per_day_sync_wizard)

<a id="review-public-ab-uom"></a>

### `public.ab_uom`

Defines historical large, medium and small product units. The size and number of pieces per box identify the old unit used by product records and the conversion script.

- **Ownership evidence.** An earlier revision of `ab_product` declares this model at `43af8349:ab_product/models/ab_uom.py:6`. The model is missing from both registries.
- **Database evidence.** Populated. Incoming FKs from `ab_product.unit_l_id`, `ab_product.unit_m_id`, `ab_product.unit_s_id`. All three product foreign keys specify `ON DELETE SET NULL` for unit rows. Columns include `type_id`, `unit_no`, `unit_size`.
- **Source references.** No exact-name hit in the deployed custom source search. Stored replication jobs that name this model were disabled (cron IDs 16, 45, 46).
- **Refactoring impact.** Keep the table. Each of the three product unit columns contains a non-null reference. Migrate those references and verify conversion factors against historical inventory and purchase units before retirement.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_uom)

<a id="review-public-ab-uom-type"></a>

### `public.ab_uom_type`

Names the types used by historical product units. The unit conversion query also reads these names when resolving historical product/unit pairs.

- **Ownership evidence.** An earlier revision of `ab_product` declares this model at `43af8349:ab_product/models/ab_uom.py:76`. The model is missing from both registries.
- **Database evidence.** Populated. Incoming FK from `ab_uom.type_id`. Columns include `name`.
- **Source references.** No exact-name hit in the deployed custom source search. Stored replication jobs that name this model were disabled (cron IDs 16, 45, 46).
- **Refactoring impact.** Keep the lookup with `ab_uom`. Reconcile the type IDs and names used for conversion before considering removal.

[Table index](#review-index) · [SQL columns](branch-schema.md#table-public.ab_uom_type)
