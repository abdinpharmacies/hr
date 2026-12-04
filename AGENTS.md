# AGENTS.md - Odoo 19.0 Custom Addons Development Guide

Development guide for Odoo 19 custom addons in this repository. Addon paths are relative to the repository root.

## Development environment

| Odoo instance | Developer SSH command | HTTPS base URL | Development API key for this destination |
|---|---|---|---|
| Central | `ssh vps-demo-erp19` | `https://demoerp.abdinpharmacies.com` | `304c42a19da89679e00bdc3b3c7e2df222d93b9c` |
| Branch 1 | `ssh proxmox-3` | `https://branch1.abdinpharmacies.com` | `a054835bf15f1036f27714908b4ff9fff835635b` |

Use SSH for server administration. The addons communicate over HTTPS.

### How Branch 1 communicates with Central

1. **Configure the destination on Branch.** In **Settings → Technical → Parameters → System Parameters**, set `ab_central_branch_connection.url` to the Central HTTPS URL, `ab_central_branch_connection.database` to the actual Central Odoo database name (confirm it on Central), and `ab_central_branch_connection.api_key` to the Central-issued Inventory Writer key. Configure `decryption_key` in the Branch server configuration before saving the key. The Branch key is for requests addressed to Branch; it is not used for a Central callback in this flow.
2. **Identify the branch.** Match the replica serial and **Allowed Sales Stores** on both instances. Branch sends the Central key as a bearer token, the Central database in `X-Odoo-Database`, and its replica serial in `X-Branch-Replica`. The existing Branch database UUID identifies the origin. Central validates the identity and enforces store and company scope. Never change `database.uuid` to enroll a branch.
3. **Synchronize inventory and sales.** Branch downloads stock for its allowed stores and reserves sold quantities locally. After the first full stock download for a store, supported sales, returns, payments, and refunds can continue during a Central outage. Pending operations synchronize when the connection returns.
4. **Synchronize master records.** With `ab_branch_gateway` enabled, Branch queues permitted changes and sends them to `/ab_central_sync/v4/models/<action>`. Central applies its model and field policies. A queued request is not a saved master record: accepted changes appear on Branch through enabled replication.
5. **Check status and recover.** Inspect **Branch Synchronization → Operations** and **Branch Model Requests** on Branch without creating a sale or changing stock. To enroll or refresh the connection, an administrator uses **Connect to Central** in Operations; this updates connection state and refreshes gateway policies. For an uncertain delivery, check the original request and retry with the same identity. Correct authentication or validation failures before retrying.

See [Branch synchronization](ab_branch_sync/README.md) and [Branch model gateway](ab_branch_gateway/README.md) for module-specific setup and recovery.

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

## Pharmacy ERP Data Protection Rules

### Rule #1

No operation may risk inventory corruption, pricing corruption, or branch data leakage.

When uncertain, preserve data and reject destructive changes. For a pharmacy chain, inventory integrity is usually the single most important technical rule; wrong stock quantities replicated across branches can be more expensive than an obvious table failure.

### Critical Business Data

The following records must never be physically deleted:

- Products
- Product Categories
- Suppliers
- Purchase Orders
- Sales Orders
- Inventory Adjustments
- Inventory Transfers
- Stock Recycling Records
- Contracts
- Price Lists
- Branches
- Warehouses

Use:

```python
active = fields.Boolean(default=True)
```

instead of deletion whenever possible.

### Inventory Protection Rules

Agents must never directly modify computed or system-managed inventory quantities:

- `qty_available`
- `virtual_available`
- `free_qty`
- `incoming_qty`
- `outgoing_qty`

Forbidden:

```python
product.qty_available = 100
```

Inventory changes must occur through:

- Stock Move
- Inventory Adjustment
- Transfer
- Receipt
- Internal Transfer
- Approved Stock Recycling Process

Direct quantity edits are one of the most common causes of corrupted stock in pharmacy systems.

### Product Master Protection

After product creation, the following fields should not be editable by normal users:

- Product Code
- Barcode
- External Reference

Only Inventory Manager or System Administrator users should be able to modify them. This prevents inventory mismatches across branches and external systems.

### Branch Security Rules

Users assigned to a branch can view their branch data only.

They cannot view other branches unless they belong to an authorized higher-level group, such as:

- Manager
- Regional Manager
- Administrator

See the detailed inherited-admin guard rule in Development Rules before implementing branch restrictions.

### Pricing Protection

Every price modification should log:

- `old_price`
- `new_price`
- `changed_by`
- `change_date`

Prefer creating a dedicated history model such as `ab_product_price_history` instead of overwriting prices without traceability.

### PostgreSQL Backup Rules

Recommended pharmacy production backup retention:

- Hourly: 72 backups
- Daily: 60 backups
- Weekly: 24 backups
- Monthly: 24 backups

Inventory and pricing mistakes may only be discovered several weeks later.

Create a dedicated PostgreSQL backup before:

- Mass Price Update
- Mass Product Import
- Mass Barcode Update
- Inventory Adjustment Import
- Stock Recycling Batch
- Supplier Synchronization

Example:

```bash
pg_dump \
  -U odoo19 \
  -F c \
  -d abdin_prod \
  -f before_mass_import_$(date +%F_%H-%M).backup
```

### Odoo Upgrade Rules

Never run this during normal module development:

```bash
-u base
```

Use targeted upgrades only:

```bash
-u ab_stock_recycling
-u module1,module2
```

Reason: `-u base` validates every view and inherited XML across the database and can expose unrelated issues during a focused module change.

### Git Rules For Hotfix Transfers

Before cherry-picking between branches such as `dev`, `ab_stock_recycling`, `ab_quality_assurance`, and `ab_orders_management`:

```bash
git log --oneline branch_name
```

Identify exact commits and prefer:

```bash
git cherry-pick <commit_hash>
```

Avoid merging a whole feature branch for hotfix transfers unless explicitly requested. This keeps module histories isolated.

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

## Development Rules

1. Python models and logic first.
2. Security next.
3. XML views, actions, and menus next.
4. Data only when required.
5. Tests last.

6. **Avoid hard model dependencies in field declarations.**

   A `Many2one`, `One2many`, or `Many2many` field to a model from another module creates a **registry-level dependency** — Odoo must resolve that model at module load time. If the external module is missing, the entire module crashes on install/upgrade.

   **Preferred approach:** Use Python-level validation at runtime instead of a database field + record rule.

   ```python
   # ❌ Avoid — creates hard schema dependency
   class ResUsers(models.Model):
       _inherit = 'res.users'
       branch_store_id = fields.Many2one('external_module.model')

   # record rule referencing user.branch_store_id.id

   # ✅ Better — validate at runtime, no schema coupling
   class MyModel(models.Model):
       def _get_user_store(self, user):
           return self.env['external_module.model'].search([...], limit=1)

       @api.constrains('store_ids')
       def _check_user_store(self):
           for rec in self:
               store = rec._get_user_store(self.env.user)
               if store and rec.store_ids != store:
                   raise ValidationError(_("..."))
   ```

   This way the module installs cleanly even when the external module is absent, and the external model is only queried at runtime (where failures are handled gracefully).

7. **Guard branch/restricted group logic against inherited admin access.**

   When you modify `base.group_system` via `implied_ids` to include your module's groups, every system (Settings/Admin) user automatically inherits **all groups in the chain**. This means `has_group('your_module.branch_role')` returns `True` for admin even though admin has no department/branch configured.

   **Always check the highest privilege group first** before applying branch-level restrictions. If the user has the manager or admin group, skip the branch role check entirely.

   ```python
   # ❌ Bad — admin inherits branch_role via implied_ids chain and hits the validation
   def btn_get_overstock_for_stores(self):
       if self.env.user.has_group('ab_stock_recycling.group_ab_stock_recycling_branch_role'):
           branch_store = self._get_branch_store_for_user(self.env.user)
           if not branch_store:
               raise ValidationError(_("User has 'Branch Role' but not linked to department"))

   # ✅ Better — check highest group first, branch logic only for non-admin users
   def btn_get_overstock_for_stores(self):
       if self.env.user.has_group('ab_stock_recycling.group_ab_stock_recycling_manager'):
           pass  # managers/admins bypass branch store restriction
       elif self.env.user.has_group('ab_stock_recycling.group_ab_stock_recycling_branch_role'):
           branch_store = self._get_branch_store_for_user(self.env.user)
           if not branch_store:
               raise ValidationError(_("User has 'Branch Role' but not linked to department"))
   ```

   The same pattern applies to `_default_overstock_store_ids` or any default/get method that returns branch-scoped values. Always let admin/managers fall through to the unrestricted path.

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

## XML Rules

- All UI must be defined in XML.
- Always use view inheritance.
- Avoid positional XPath.
- Use stable anchors.
- **Order data records by dependency.** Within a single XML file, a record referenced by `ref()` in an `eval` attribute must be defined before the record that references it. Otherwise fresh install fails with `External ID not found` because Odoo processes the file sequentially.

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

#### Record Rule Semantics

Record rules restrict which rows remain accessible after the ACL check.

- If an ACL grants an operation and no applicable record rule restricts it, all
  records of that model are accessible for that operation.
- Global rules intersect with all access. Group rules are combined as allowed
  alternatives and then intersected with global rules.
- `perm_read`, `perm_write`, `perm_create`, and `perm_unlink` on an `ir.rule`
  indicate the operations for which its domain applies; a false flag is not an
  explicit denial.
- Use record rules for stable row ownership and isolation such as user,
  requester, assigned employee, department, branch/store, workflow participant,
  and `company_ids`.
- Branch-sensitive models must include branch filtering on parent and child
  models. A secure header with unrestricted lines can still leak branch data.
- State-dependent write domains should be paired with Python validation so that
  a crafted direct method call cannot bypass the business transition rules.
- Provide an explicit unrestricted manager/administrator rule only when that
  role is intended to see every row.

Typical project pattern:

```text
Requester -> own requests
Branch Receiver -> assigned branch records in active states
Department Manager -> managed/assigned department records
Manager/Administrator -> all records
```

#### Field Security

- Protect sensitive fields with the Python field `groups=` attribute. XML
  invisibility alone is not sufficient.
- Apply field groups to salary, payment details, credentials, integration
  tokens, private contact data, and raw external payloads as applicable.
- A user who can read a model should not automatically receive every sensitive
  field on that model.
- When using `ab_smart_security_manager`, treat it as an additive role/ACL and
  field-access overlay. It does not replace module record rules and cannot
  revoke access already granted by a broader ACL from another group.

#### Python Authorization and `sudo()`

- Use Python checks for workflow actions, state transitions, branch assignment,
  and invariants that cannot be represented safely by a static record domain.
- Raise `AccessError` for authorization failures and `ValidationError` or
  `UserError` for business-state failures as appropriate.
- Never rely on a computed UI flag such as `can_edit` as the only enforcement;
  repeat the authorization check inside the invoked method.
- Treat `sudo()` as a scoped privilege escalation. Validate the caller, role,
  branch/company scope, and target records before calling it.
- Keep elevated recordsets local to the smallest required operation. Do not
  return unrestricted `sudo()` recordsets to normal-user code.
- Public controllers and integration jobs must authenticate or validate their
  own scope before using `sudo()` because normal ACLs and record rules are then
  bypassed.

#### Permission Review Checklist

For every new or changed business model, verify:

1. The group hierarchy and all inherited groups are intentional.
2. The ACL matrix covers read/write/create/unlink with least privilege.
3. Ordinary users cannot read another user's records unless intended.
4. A branch user cannot read or modify another branch's header or line records.
5. Company-scoped models use the allowed company set where applicable.
6. Managers and administrators receive the intended broader access without
   being trapped by inherited lower-role checks.
7. Sensitive fields are unavailable through direct ORM reads for unauthorized
   users, not merely hidden in views.
8. Workflow methods reject unauthorized direct calls.
9. Every `sudo()` path preserves user, branch, company, and record scope.
10. Tests cover one allowed and one denied case for ACLs, record rules, field
    access, and critical workflow methods.

When auditing an existing module, distinguish a UI action domain or search
filter from a real record rule. Action domains improve navigation but do not
provide row-level security.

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
- Use XML IDs only.

## AI Agent Rules

Agents must:

- Not refactor unrelated files.
- Not rename XML IDs unless instructed.
- Make the smallest valid diff.
- Reject deprecated APIs.
