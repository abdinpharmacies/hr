# Direct branch uploads

Authenticated `/ab_odoo_sync/upload` requests store valid rows in
`ab_odoo_sync_upload_record`, then apply eligible rows in the same request before
acknowledging delivery. Each branch, source model, and source record ID has one
row containing its highest received revision. Newer revisions replace the
payload; only the latest changed revision in a batch is mapped. Identical retries
and older revisions do not trigger mapping or reset application state.
Conflicting content for the same revision or detectable reuse of a current event
UUID is rejected. Historical event IDs are not retained after replacement.

Without an active profile, uploads remain Pending Mapping. With an active
mapping profile but **Apply on Receipt** disabled, uploads remain Pending.
Raw Only and Ignore retain existing handling.
Malformed rows, protected models, and mismatched branch identities are rejected
individually so the sender retains them for correction and retry.

The response shape is unchanged. `accepted` includes stored rows even if mapping
fails, as well as unchanged retries and older revisions; `ignored` counts
unchanged rows. `failed` and indexed `errors` describe rejected delivery rows,
not mapping failures. The legacy `queued` counter is always `0`. Storage or
commit failures return HTTP 503 without an acknowledgement; invalid envelopes
return HTTP 400. No branch sender changes are required.

**Apply on Receipt** controls immediate mapping for active Mirror Sync Model or
Business Model profiles and keeps the existing profile settings. Each mapping
attempt has its own savepoint. If it fails, the target changes from that attempt
are rolled back and **Received Uploads** shows **Failed** and the error message.
The raw payload and successful mappings of other rows are retained. There is no
report apply cron, background job, or automatic retry. Saving a profile or field
mapping does not reprocess older uploads. Create missing profiles explicitly.

**Map When** is an optional domain on the incoming payload, not a query on the
target rows. It supports plain scalar fields, `=`, `!=`, `in`, `not in`, and
`&`, `|`, `!`. Blank or `[]` matches all uploads. A missing or non-scalar field
referenced by the domain cannot pass it. A nonmatching upload remains stored and
acknowledged as **Waiting for Condition**. The same rule applies to manual replay.

- Sales headers default to `[('status', 'in', ['pending', 'saved'])]`.
- Return headers default to `[('status', '=', 'saved')]`.
- Sales and return lines wait for their corresponding header in the same branch
  to be mapped with a matching latest upload. When both arrive in one batch, the
  header maps first. A previously received line is not automatically replayed.
- Other profiles have no default domain and their auto-apply settings do not
  change. Archive events and rejections/cancellations of an existing mapped sales
  or return header can bypass the domain so already reported records are updated.

The mapper never creates a placeholder for a missing relation or reserves a
database ID. Business Model profiles can only update an existing target; normal
Mirror Sync Model profiles still create full report rows with ordinary Odoo IDs.
Missing references, including stores, customers, and cost centers, are reported
as **Waiting for Reference** without publishing an incomplete target row.

Optional `ab_sales_header.applied_program_ids` is an exception: the mapper checks
promotion IDs once per upload batch, links existing promotions, and publishes the
sale as **Partially Applied** with the missing IDs in **Error Message**. The
foreign keys remain intact. Use the stored upload to identify unresolved
promotions before treating an empty promotion link as no promotion. Master-data
replication owns promotion creation; complete the links with **Reapply Mapping**
once the actual promotion records are available.

**Reapply Mapping** runs immediately, even with **Apply on Receipt** disabled.
It uses the current active apply-capable profile, mappings, and per-upload
overrides. Successful selected records are retained when another fails; the
notification reports applied, partial, waiting, failed, and busy/skipped totals. Busy records
can be retried. Large selections take longer, and request-level failures can roll
back the request. No per-record commits or background fallback are used. For
large or relationship-heavy uploads, check batch timings against the branch HTTP
timeout (60 seconds by default) and reduce the branch batch size if needed.

On passive reporting targets with Odoo access logging disabled, source
`create_uid`, `create_date`, `write_uid`, and `write_date` can be mapped as stored
source data even though the reporting UI remains readonly. User fields resolve
to existing `ab_users` source IDs, not local Odoo user IDs or newly created
placeholders. Ordinary Odoo
models and other readonly/computed fields retain their mapping protections.

An enabled **Ignore** mapping handles its source field without writing a target
field or marking the upload Partially Applied. Ignore mappings need no target
field and cannot be Required. Disabled mappings are intentionally ignored; per-upload
overrides take precedence. Archive operations also honor explicit ignores.
The four sales/returns profiles initially map the four audit fields and ignore
`activity_ids`, `message_follower_ids`, `message_ids`, and `push_message`.
Other unhandled fields, including `replication_posted` and `return_client_token`,
still cause partial status. Existing results change only when reapplied.

Turning **Sync Enabled** off selects Ignore and clears Required. Turning it on
infers a compatible type from the current source/target metadata and relation
settings, without storing a previous type. Scalars use Direct Value; supported
relations use source-ID sync, or stable-key mapping when both keys are configured
and permitted. Source-user and report-owned relation restrictions still apply.
Missing, incompatible, one-to-many, or protected fields remain Ignore for manual
configuration. Mapping Type is editable only while enabled. Explicit types sent
for enabled mappings are validated normally. Target and relation-key settings are
preserved while disabled; Required must be selected again if needed.

The 19.0.1.7.2 upgrade normalizes existing disabled mappings and overrides without
queuing feeders or reapplying uploads. Reapply selected uploads to refresh their
stored skipped-field lists and application status.

The legacy receipt model is removed in 19.0.1.7.0. Its bounded upgrade cleanup
deletes receipt-specific jobs and metadata and drops its table, without migrating
any receipt data. Finish any manual preservation before upgrading. Other upload
records, mapping settings, identities, and business tables are retained. No
automatic vacuum, retention task, or historical replay is added.

Deployment: prepare a report database backup, pause intake, and upgrade only
`ab_odoo_sync_mapping`. The 19.0.1.9.0 upgrade sets the domains only where blank,
disables the legacy placeholder setting, and does not change historical uploads
or master data. Start with a small manual replay after verifying that referenced
master records exist. The 19.0.1.8.0 upgrade retired the old cron and mapping
jobs; do not uninstall `queue_job` if other addons use it. Branch-side delivery
is unchanged. Do not run `-u base` or bulk replay as part of deployment.
