# AGENTS.md - Odoo 19.0 Custom Addons Development Guide

Development guide for Odoo 19 custom addons in this repository. Addon paths are relative to the repository root.

## Plan locations, modules, and restricted changes

- In every plan, verify the target host, absolute worktree path, and current Git branch. List the modules and standalone repository files that will change at each location. Use `local` for the current machine.
- Make the locations prominent: `***Modules to update (host:/absolute/path:branch): module_a, module_b.***` and `***Repository files to update (host:/absolute/path:branch): AGENTS.md.***` Say when no modules will change.
- The location notice is informational; no separate worktree confirmation is required. If the user says to use a different host, resolve the path and branch there and update the affected location in the plan. Report any scope changes before making them. The restricted-change approvals below still apply.
- Before making any of the following changes, explain the specific proposed changes, ask for approval, and wait until the user explicitly says `carrot` to authorize them:
  1. Changing database table structures, including adding tables or fields and changing field types.
  2. Adding or removing module dependencies.
  3. Adding hooks of any type.
  4. Creating, modifying, or removing security groups, access rights, or record rules.
- A task request, plan approval, or general instruction to implement does not replace the required `carrot` authorization.
- Authorization applies only to the changes presented for approval. Additional restricted changes require a new request and `carrot` response.
- These approval requirements also apply when another repository rule calls for a restricted change. Existing stricter restrictions remain in force.

## Standalone scripts

- Distinguish where a script is edited, where it runs, and which hosts it targets. Unless the user explicitly requests a host-specific script, make it runnable on other compatible hosts without source edits. For example, an SSH loop written on `vps-demo-erp19` should also run on `vps-erp19` with that environment's branch targets. Building a portable script does not authorize running it on other hosts.
- Treat environment-specific values such as SSH targets, paths, and database names as overridable defaults, not restrictions. Document the defaults, prerequisites, and command-line options. For example, use `--config /opt/odoo19/conf-erp19.conf` to override the default `/opt/odoo19/odoo19.conf`. If the selected file is missing or unreadable, stop before making changes, name the attempted path, and explain how to override it: `/opt/odoo19/odoo19.conf does not exist. Use --config to specify the correct Odoo configuration file.`
- When run without arguments in an interactive terminal, prompt for each input and show its default where available: `Enter Odoo config file path, Enter to use default [/opt/odoo19/odoo19.conf]:` Pressing Enter accepts the displayed default. With command-line arguments or no interactive terminal, do not prompt: use explicit values first, then defaults, and report any missing required inputs.
- For scripts that take a date range, provide documented defaults and accept overrides such as `--from 2026-12-25 --to 2026-12-26`. Include both full calendar dates, even when filtering timestamps. Reject invalid dates or reversed ranges with a clear error.

## Demo and production environments

The demo mirrors the production Odoo 19 topology with two branches. Use the SSH targets below for server administration; Odoo integrations use HTTPS.

| Role | Demo SSH target(s) | Production SSH target(s) |
|---|---|---|---|
| Central ERP | `vps-demo-erp19` | `vps-erp19` |
| Branches | `proxmox-1`, `proxmox-2` | `abdin-N` |
| CRM / Call Center | `proxmox-crm` | `vps-crm19` |

`abdin-N` is a naming pattern: use the actual SSH target for the intended production branch. Central owns shared master data and stages stock; branches run store sales, returns, cashier settlement, and local sellable stock. CRM handles customer-facing work and routes requests to the branch that serves the order.

The Demo Central HTTPS base URL is `https://demoerp.abdinpharmacies.com`. For other instances, confirm the configured HTTPS URL and database on the intended host rather than inferring them from the SSH name. Keep Demo and Production connections separate. Provision API keys for the intended destination and environment; store them in the integration configuration, not in repository files.

### How branches communicate with Central

1. **Configure the destination on Branch.** In **Settings → Technical → Parameters → System Parameters**, set `ab_sales.central_url` to the Central HTTPS URL, `ab_sales.central_db` to the actual Central Odoo database name (confirm it on Central), and `ab_sales.central_api_key` to the Central-issued Inventory Writer key. Configure `decryption_key` in the Branch server configuration before saving the key. The Branch key is for requests addressed to Branch; it is not used for a Central callback in this flow.
2. **Identify the branch.** Match the replica serial and **Allowed Sales Stores** on both instances. Branch sends the Central key as a bearer token, the Central database in `X-Odoo-Database`, and its replica serial in `X-Branch-Replica`. The existing Branch database UUID identifies the origin. Central validates the identity and enforces store and company scope. Never change `database.uuid` to enroll a branch.
3. **Synchronize inventory and sales.** Branch downloads stock for its allowed stores and reserves sold quantities locally. After the first full stock download for a store, supported sales, returns, payments, and refunds can continue during a Central outage. Pending operations synchronize when the connection returns.
4. **Synchronize master records.** With `ab_branch_gateway` enabled, Branch queues permitted changes and sends them to `/ab_central_sync/v4/models/<action>`. Central applies its model and field policies. A queued request is not a saved master record: accepted changes appear on Branch through enabled replication.
5. **Check status and recover.** Inspect **Branch Synchronization → Operations** and **Branch Model Requests** on Branch without creating a sale or changing stock. To enroll or refresh the connection, an administrator uses **Connect to Central** in Operations; this updates connection state and refreshes gateway policies. For an uncertain delivery, check the original request and retry with the same identity. Correct authentication or validation failures before retrying.

Configure direct master-data replication separately using `ab_odoo_replication.central_url`, `ab_odoo_replication.central_db`, and `ab_odoo_replication.central_api_key`. Both flows may use the same encrypted credential if the Central user is authorized for both.

See [Branch synchronization](ab_branch_sync/README.md) and [Branch model gateway](ab_branch_gateway/README.md) for module-specific setup and recovery.

### How CRM communicates with branches

CRM uses the [Branch API](ab_branch_api/README.md) over HTTPS to check stock and, where supported, submit Call Center sales and returns for the selected store. The receiving branch validates store scope and posts through its native workflow; CRM does not keep a separate stock ledger. New customer registration goes through Central via the branch integration.

### Branch pending inventory and saved stock

- Central owns `pending_main` and `pending_store` for Branch stores. Central users may stage or recall these balances without Branch approval. Branch displays Central's current pending balances and must not independently change a pending stage or persist a second copy of it. Any Branch request to change a pending stage requires Central to be online and authoritative.
- For Branch-bound stock, Central must not offer or accept a manual Save. Only an authorized receiver for the destination Branch can confirm receipt or release from POS Pending Stock or the Transfers Pending Stock screen. Keep purchase receipts and stock transfers on their existing confirmation workflows. A negative local hold is a reservation, not a saved receipt or a mirrored pending balance.
- Branch posts sellable stock (`saved`, or saved store stock) only after Central acknowledges the original Branch confirmation. On rejection, do not credit Branch. If delivery is uncertain, check or retry the same request and reconcile it exactly once. Do not claim a local rollback reverses a committed HTTPS operation on Central.

### Branch POS sale lifecycle

- **Draft:** Keep unsent bills in the POS workspace and its draft backup (`ab_sales_pos_draft_cache`), not in `ab_sales_header`. Draft edits and deletion do not affect inventory or the cashier. A rejected submission leaves the draft intact and creates no committed invoice.
- **Pending:** Commit the invoice, verified Branch stock deductions and the sync record together only after submission passes Branch validation. An approved stock shortage is eligible: deduct available verified quantities and mark the rest **Awaiting Stock Reconciliation**. Keep `PrePending` for existing records; never commit it for new POS submissions.
- **Saved:** Transition from Pending only when authorized cashier payment commits. Approved stock shortages do not block settlement. Payment does not deduct stock again; a later reconciliation deducts only the missing quantity and does not change the payment state. Central delivery is tracked separately from the sales lifecycle.
- **Check Bill:** Look up the original token in Branch PostgreSQL, never resubmit from this button. Open the existing invoice form under normal permissions, or restore editable/deletable draft status once Branch confirms no invoice exists. Keep the recovery lock while a submission is still in flight or Branch cannot verify the result; Central connectivity alone is not a reason to lock. Recheck the token when deleting a draft backup to protect concurrent submissions and existing invoices.

### Stock lifecycle and process mapping

- Central owns `pending_main` and `pending_store` for Branch stores. A positive
  net `pending_store` batch must be receivable by an authorized operator at that
  store through **Pending Stock**. Central users can stage or recall the
  quantity but cannot use manual Save for an enrolled Branch store. Use the
  verified source document and batch snapshot; show orphan or ambiguous
  balances for review without inventing a receipt.
- `saved` movements determine sellable stock. Pending credits are not sellable.
  Branch may use a local negative hold while waiting for Central; reconcile it,
  never post the saved debit on top of that hold. Branch credits stock only after
  Central acknowledges the receipt. For an uncertain result, retry the original
  request; never post a second movement or assume both databases rolled back.

| Process | Example and expected stock movement |
|---|---|
| **Purchase** | Central posts `+10 pending_main`, then stages `+10 pending_store` for the receiving Branch. Branch Receive saves `+10` once; Reject with a reason takes the batch back to `pending_main`, without crediting the Branch. |
| **Purchase Notice** | A stock-bearing supplier addition of 3 follows the purchase receipt path. A supplier return of 3 reduces the original eligible stock by `−3` at its current stage: consume a linked pending balance/reservation first when applicable; otherwise debit verified `saved` stock. Do not debit saved stock twice or turn a credit-only notice into a receipt. |
| **Opening Balance** | Stage `+20 pending_main` to `+20 pending_store` for the owning Branch, with an identified batch and source. Only the Branch receipt makes it `saved`. Existing `+20 saved` opening stock is not staged or received again. An ambiguous legacy opening balance needs review. |
| **Transfer dispatch and receipt** | From verified saved units at Store 1, Central posts `−5 saved` at Store 1 and `+5 pending_store` at Store 2. Store 2 receives through Pending Stock; only its `+5` changes to `saved`. |
| **Transfer rejection or cancellation before receipt** | Keep `−5 saved` at Store 1, mark the original `+5` at Store 2 `cancelled` (retain history), and create one linked `+5 pending_store` return at Store 1. Store 1 uses the normal Receive action when the stock is physically back. No extra debit at Store 2, no immediate refund of stock to Store 1, and no separate return state or confirmation action. A transfer already received requires a new authorized reverse transfer, not rejection of the old receipt. |
| **Reservation, recall and release** | A same-store reservation commits `−4 saved` and `+4 pending_main`. Central stages the batch as `pending_store` for that store. The receiver can save the staged balance or reject it back to `pending_main`. A supplier notice that consumes 1 from the reservation leaves only 3 to release. |
| **Sales and payment** | A draft posts nothing. Verified committed sale of 2 posts `−2 saved` once; an approved stock shortage remains for reconciliation. Payment does not deduct again. The Branch owns its committed local deductions and synchronizes them using the original operation identity. |
| **Sales Returns and refunds** | An authorized, restockable return of 1 against the original sale can post `+1 saved` once to the verified batch. Check the remaining returnable quantity; a payment refund alone or a non-restockable return does not add sellable stock. |
| **Adjustments, write-offs and stock counts** | Post only a verified difference through the owning workflow, e.g. `−2 saved` for approved damaged stock. Never use an adjustment to clear or receive a pending batch, bypass a movement owner, or repost an inventory snapshot. |
| **Vendor/Central physical return** | A Branch-to-Central return follows its authorized route. Central can receive for a Central-owned destination only; if the destination is enrolled as a Branch, that Branch must receive its own pending stock. |

## Addon development

Scope:

- Backend Python ORM
- XML views, actions, menus, security, and data
- JS and assets only when the module truly needs them
- Testing and module packaging

Module creation rules:

- Follow the provided `ab_template` scaffold unless the module goal clearly requires extra files.
- Use English for agent updates, implementation summaries, diagnostics, and technical explanations unless the user explicitly requests another language. Arabic remains valid for UI translations and business message content.
- Do not create demo data files for any module or test model.
- Do not add unnecessary database edits, cron jobs, hooks, triggers, or direct SQL.
- Treat new production modules as clean installations by default. Do not add `migrations/`, pre/post-init hooks, or legacy-data compatibility code for development databases.
- Add a migration or lifecycle hook only when an explicitly identified deployed production version requires a bounded schema, metadata, or data transformation.
- Development database records and XML-ID ownership are not reasons to ship migration code when that database will not be promoted to production.
- Do not use `env.ref()` to create records in other modules.
- Do not edit shared frontend components in a way that can affect other modules.
- If frontend work is required, create new module-scoped classes, components, or templates and connect them only to the working module.
- Keep the module self-contained and limit changes to the module being developed.
- Use underscores `_`, not dots `.`, in module technical names and every custom model technical name.
- Put all security configuration in the module `security/` folder. Security groups, ACLs, record rules, privileges, and implied groups belong in XML/CSV security files, not Python.
- Do not create, update, or configure `res.groups` or group membership from Python code.
- Do not add hooks. Do not add `pre_init_hook`, `post_init_hook`, `uninstall_hook`, empty hook files, or manifest hook declarations unless the user explicitly asks for a bounded deployed-production migration.
- When a module uses `ab_hr` models or fields, add `ab_hr` in `depends`.
- When a module needs another module installed or upgraded, use manifest dependencies or manifest `auto_install` only. Do not auto-install modules from Python code.
- For work on Telegram bot messages, keep changes inside `ab_telegram_bot` unless the user explicitly names another module.
- Keep `author` for company/team ownership.
- All new modules include `developer = "'<current git user>',"` in `__manifest__.py`.
- Before finishing any newly created module, verify its `__manifest__.py` includes `developer = "'<current git user>',"` without replacing the team/company `author`.
- For every module you work on, create `<module_name>/changelog.d` if it does not already exist.
- Keep `<module_name>/changelog.d` as a concise reference for recent commits and current uncommitted changes in that module.
- Before updating a module changelog, inspect `git show` for recent relevant commits and `git diff` for current working-tree changes.
- Use the same changelog pattern: commit hash, author, date, original commit subject, user-facing change bullets, and a `Files changed:` list.
- For current uncommitted work, add a `Current changes before commit:` section with accurate bullets and files from `git diff`; do not copy stale bullets from older commits.
- Do not include unrelated module files in a module changelog.


### Translation Rules

For translation files such as `ar.po` and `ar_001.po`, agents must:

- Preserve existing `msgid` values.
- Append translations when needed.
- Avoid mass regeneration.
- Never delete `ar.po` or `ar_001.po` during upgrades.
- Keep English as the source language in Python, XML, JavaScript, and OWL
  templates. Arabic must be shown only through Odoo translations when the user's
  language is Arabic.
- Do not hardcode Arabic in Python labels, XML views, actions, menus, JS
  strings, or OWL templates.
- For every user-facing text changed or added, maintain the Arabic and English
  pair: English source in code/XML/JS and Arabic in both translation files.
- Before finishing any module change, explicitly check every new or updated
  user-facing string and ensure its translation is added or updated in both
  `i18n/ar.po` and `i18n/ar_001.po` for that module.
- Wrap frontend JavaScript user-facing strings with `_t(...)`.
- For XML and template text, keep English source strings and translate them
  through `.po` files.
- Support both Arabic language codes by maintaining `i18n/ar.po` and
  `i18n/ar_001.po`.
- When adding or repairing translations for a module, first export the module POT
  from Odoo 19 so references match what Odoo imports.
- If translation files already exist, append or merge missing untranslated
  entries into the exported translation workflow instead of replacing unrelated
  translations.
- Validate translation files with `msgfmt --check-format`.
- After upgrading the target module, verify at runtime with a user/context
  language such as `ar_001` that at least one action, menu, or view differs from
  `en_US`.

Recommended Odoo 19 translation workflow for a single module:

```bash
odoo-bin -c <config> -d <db> -u <module_name> --stop-after-init
odoo-bin i18n export \
  -c <config> \
  -d <db> \
  -l pot \
  -o /tmp/<module_name>.pot \
  <module_name>
```

Then build or update:

```text
<module_name>/i18n/ar.po
<module_name>/i18n/ar_001.po
```

Required PO headers:

```text
Language: ar
Language: ar_001
```

Do not use `-u base` for translation work; upgrade only the target module.

## Odoo 19 Compatibility Notes

### Views

- List views use `<list>` instead of `<tree>`.
- `view_mode` must use `list`, not `tree`.
- Kanban templates use `<t t-name="card">`, not `kanban-box`.
- `attrs` and `states` are rejected in 19.0.
- Use Python boolean expressions in XML instead.

Example:

```xml
<field name="field_b" invisible="field_a == 4"/>
```

### JavaScript and Assets

- Legacy `odoo.define(...)` is deprecated.
- Use ES modules with `/** @odoo-module **/`.
- Register assets in `__manifest__.py`.
- Do not add new `assets.xml` files.
- Use JavaScript expressions in OWL templates and escape `&` as `&amp;` in XML. Put multi-statement event handlers in component methods.
- Bundle fonts and other assets locally rather than relying on external SCSS imports.
- For interactive bulk results, use a module-scoped OWL dialog launched by a client action. Reserve validation errors for failed operations.

Example:

```javascript
/** @odoo-module **/
import { ... } from "@web/...";
```

### Constraints

- Use `models.Constraint` instead of `_sql_constraints`.

Example:

```python
_uniq_name = models.Constraint(
    'UNIQUE(name)',
    'Name must be unique.',
)
```

### Domains

- Use `fields.Domain` for new code.
- `fields.Domain.OR(...)` returns a Domain object, not a list.
- For XML-RPC, convert the domain to a list when needed.
- Avoid uppercase domain operators, `<>`, `==`, raw `SQL(...)`, and `group_operator`.

Example:

```python
from odoo import fields

domain = fields.Domain('name', '=', 'abc') | fields.Domain('phone', 'ilike', '7620')
```

## Repository and Environment

Addon structure:

```text
addon_name/
├── __manifest__.py
├── __init__.py
├── models/
│   ├── __init__.py
│   └── [model_files].py
├── views/
│   └── [view_files].xml
├── security/
│   ├── security_groups.xml
│   ├── record_rules.xml
│   └── ir.model.access.csv
├── data/                # optional, non-demo runtime data only
├── wizard/              # optional
├── report/              # optional
└── static/
    └── description/
        └── icon.png
```

Template rules:

- Create only the files and folders the module actually needs.
- Use `data/` only for required runtime records such as sequences or defaults.
- Do not create `demo/` files.
- Keep production addon packages runtime-only. Do not ship `tests/`, test fixtures, migration folders for development databases, or generated `__pycache__` files.
- Keep the module aligned with the provided template and avoid extra scaffolding.

Manifest example:

```python
{
    'name': 'ab_template',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': '<module category>',
    'author': 'Abdin Pharmacies',
    'developer': '<current git user>',
    'application': True,
    'depends': ['base'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
    ],
    'installable': True,
}
```

Python:

- Python 3.10 or newer.
- Use virtual environments.
- Every Python file in a module `models/` folder must be imported from that module's `models/__init__.py`.
- Always use recordsets.
- Avoid per-record queries.
- Use `mapped()`, `filtered()`, and `sorted()` on recordsets.

Method overrides:

- Must support multi-recordsets.
- Must call `super()`.
- No side effects in loops.

Forbidden APIs:

- `odoo.osv`
- `record._cr`
- `record._uid`
- `record._context`

Required:

- `record.env.cr`
- `record.env.uid`
- `record.env.context`

## Security

Every model must have:

- `ir.model.access.csv`
- Record rules if applicable
- Correct group usage

Security layer order:

1. `ir.module.category`
2. `res.groups.privilege`
3. `res.groups`

Example:

```xml
<record id="module_category_xxx" model="ir.module.category">
    <field name="name">Module Name</field>
</record>

<record id="privilege_xxx_access" model="res.groups.privilege">
    <field name="name">Access</field>
    <field name="category_id" ref="module_category_xxx"/>
</record>

<record id="group_xxx_user" model="res.groups">
    <field name="name">Users</field>
    <field name="privilege_id" ref="privilege_xxx_access"/>
</record>
```

### Project Permission Architecture Reference

Permission design in this repository is layered and module-owned. Apply the
layers in this order when designing or reviewing access:

```text
User
  -> direct groups + implied groups
  -> model ACLs (read/write/create/unlink)
  -> record-rule domains
  -> field-level group restrictions
  -> Python workflow and scope validation
  -> menu/view/button visibility
```

The UI layer is not a security boundary. A hidden menu, page, field, or button
must always be backed by ACLs, record rules, field groups, or Python validation
because records and methods may still be reached through imports, RPC, server
actions, or other model code.

#### Group Design

- Define `ir.module.category`, then `res.groups.privilege`, then `res.groups`.
- Build explicit role ladders with `implied_ids`, for example User -> Manager ->
  Administrator.
- Give every ACL an explicit group. Do not leave `group_id` empty.
- Do not imply a business role from `base.group_user` unless every internal user
  is intentionally meant to receive that role.
- If `base.group_system` implies a module administrator group, remember that
  Settings users inherit every lower group in that chain. Check the highest
  privilege first in Python, as described in Development Rule 7.
- Keep operational roles separate when they are not hierarchical. For example,
  a branch receiver and a requester may be independent roles while a manager
  may intentionally imply both.

#### ACL Semantics

ACLs answer whether a user may perform an operation on a model at all.

- ACL grants are additive across all effective groups. A restrictive ACL does
  not cancel a broader grant from another group.
- Absence of an ACL grant denies that model operation.
- Prefer a minimum matrix: read-only for reference users, bounded create/write
  for operational users, and unlink only for explicitly authorized roles.
- Critical pharmacy records should normally be archived, not granted unlink.
- Review inherited groups when evaluating effective ACLs; checking only the
  group directly assigned to the user is insufficient.


## Manifest Load Order

Use this order for new modules:

- `security/security_groups.xml`
- `security/record_rules.xml`
- `security/ir.model.access.csv`
- `views/menus.xml`
- required non-demo `data/*.xml`
- `views/*.xml`
- `wizard/*.xml`
- `report/*.xml`

## External APIs

- Legacy XML-RPC and JSON-RPC are deprecated.
- Do not build new features around them.
- Mark a Branch-to-Central document delivery job **Done** only after Central
  acknowledges receipt of the original document. Keep temporary failures
  retryable and surface rejection reasons without marking the job **Done**.
  A Central receipt that needs review acknowledges delivery, not reconciliation.

### Record Identity and Shared Master Data Sync

#### Extending Branch reporting payloads (Central and `branch19`)

- The explicit `SALES_REPORTING_FIELDS` allowlist in
  `ab_sales/models/reporting_fields.py` is the contract on both branches.
  Add each approved invoice/return field to the same model entry on both
  sides. Register the optional Central field and its reporting permissions
  first; Branch omits fields not installed locally. Verify the same meaning
  and type on both sides. Do not send every field from a record.
- Use `reporting` separately on the submitted header and each line. Send shared
  relations as numeric IDs only. For a local copy of a Central stock batch,
  send its verified Central batch ID, not the Branch copy's primary key.
  Central checks read access and scope; it derives company and currency from
  the authorized store and keeps unresolved optional IDs in restricted metadata.
  Do not send raw metadata blobs, tokens, device or session data, retry state,
  or stock evidence in the reporting extension.
- In `ab_transfer/models/workflow.py`, keep the receipt reporting event builder
  aligned with Central's allowlist. Store verified batches and transfer request
  links from the existing workflow rather than sending a second independent reference.
- Deploy Central before Branch. Verify new documents, unresolved references,
  and a replay of an already received document. Sales reporting is first-write
  only and is not part of the transaction fingerprint. Transfers retry the
  exact durable event. Do not requeue old documents to backfill reporting or
  extend the separate historical stock-proof protocol through these lists.

- On Branch and Central, use the explicit Odoo record ID in the expected
  model for business logic. Never guess a record by name, code, or a similar
  match. Do not substitute another record if the ID is missing, invalid, or
  outside the allowed scope.
- For Branch-to-Central sync of the shared master models below, send only the
  Odoo record ID for `Many2one` or a list of IDs for `Many2many`. Central uses
  those IDs directly in the expected model after validating record existence
  and applicable access, store, and company scope. Do not fall back to other
  lookup keys or create a master record to satisfy a reference.
- Before enabling direct-ID sync for a listed model, verify that Branch and
  Central use the same IDs for the same records. Add new models explicitly to
  this list with their classification when the business needs them.
- Keep unresolved optional reporting references in `json_metadata` for later
  remapping. Handle unresolved required references through the owning workflow.
  Branch-owned documents still use `(db_serial, res_id)` as their source
  identity within each model; a Branch document ID is not a Central primary key.

Shared master models:

- `ab_costcenter` — Organization: cost center
- `ab_store` — Organization: store
- `ab_hr_employee` — HR: employee
- `ab_hr_department` — HR: department
- `ab_hr_job` — HR: job
- `ab_customer` — Sales: customer
- `ab_customer_contact` — Customer data: contact
- `ab_customer_contact_way` — Customer data: contact method
- `ab_doctor` — Sales: doctor
- `ab_contract` — Sales: contract
- `ab_promo_program` — Sales: promotion program
- `ab_employee_access` — Employee access: access profile
- `ab_employee_access_sales_role` — Employee access: sales role
- `ab_employee_access_sales_job_role_mapping` — Employee access: job-to-sales-role mapping
- `ab_product` — Product catalog: product
- `ab_product_card` — Product catalog: product card
- `ab_product_barcode` — Product catalog: barcode
- `ab_product_uom` — Product catalog: unit of measure
- `ab_product_uom_category` — Product catalog: unit-of-measure category
- `ab_product_company` — Product classification: company
- `ab_product_group` — Product classification: group
- `ab_product_origin` — Product classification: origin
- `ab_product_tag` — Product classification: tag
- `ab_scientific_group` — Product classification: scientific group
- `ab_usage_causes` — Product classification: reason for use
- `ab_usage_manner` — Product classification: method of use
- `ab_taxes` — Finance: tax reference
- `ab_sales_cashier_account` — Cashier: account
- `ab_replica_db` — Infrastructure: replica identity
- `ab_store_ip` — Infrastructure: store IP configuration
- `res.partner` — Odoo master: contact
- `res.users` — Odoo master: user

## Testing

During development, before production packaging, verify at minimum:

- One business rule test.
- One access or record rule test if applicable.
- A targeted module install or upgrade with no module errors.

Development tests may live in `tests/` while a module is being implemented. Remove
the `tests/` directory from the final production addon package after the required
tests pass and retain the test results in the development record or CI output.

Run Odoo validation on alternate ports so the PyCharm-managed Odoo process does
not need to be stopped. Use `--http-port=5069 --gevent-port=5072` by default,
with `--workers=0 --max-cron-threads=0`, or choose another unused port pair if
those ports are occupied.

### Test Port Isolation

- Treat ports `4091` and `4092` as reserved for the user's PyCharm-managed
  pos19 and callcenter19 processes. Never bind a temporary agent process to
  either port unless the user explicitly requests it.
- Do not stop or restart the Odoo process managed by PyCharm merely because its
  configured HTTP or gevent port is already in use.
- Run module upgrades, test suites, asset checks, and temporary development
  servers on different unused ports by passing both `--http-port` and
  `--gevent-port` explicitly.
- If a selected test port is occupied, choose another unused port; do not
  terminate the existing PyCharm process to free it.
- Prefer `--stop-after-init` when validation does not require live HTTP. If a
  temporary server is required, track its process or execution session, stop it
  before finishing the task, and verify its HTTP and gevent ports are released
  with `ss -ltnp`.

Preferred replica upgrade example:

```bash
/opt/odoo19/venv19/bin/python \
  /opt/odoo19/server/odoo-bin \
  -c /opt/odoo19/odoo19.conf \
  -d abdin_replica19 \
  -u <module_name> \
  --stop-after-init \
  --workers=0 \
  --max-cron-threads=0 \
  --http-port=5069 \
  --gevent-port=5072
```

Add `--test-enable --test-tags /<module_name>` when running the module test
suite. No console output is acceptable when the command exits with status `0`;
use the configured Odoo log for detailed results. Verify that any alternative
config path exists and is readable before using it.

## Upgrade Safety

Code must:

- Survive 19.x upgrades.
- Avoid monkey patching.
- Avoid full JS overrides.

## AI Agent Rules

Agents must:

- Not refactor unrelated files.
- Not rename XML IDs unless instructed.
- Make the smallest valid diff.
- Reject deprecated APIs.
