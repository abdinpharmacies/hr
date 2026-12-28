Current changes before commit:
Commit: Uncommitted. No commit hash, commit author/date or original commit subject exists.
Worktree: Branch variant, local, branch branch19.
Approval evidence: The user replied carrot after the plan's Branch tables,
module-owned groups/ACLs/rules and dependencies were presented. The user later
replied rcarrot for the exact stocktaking-only ab_inventory guard described below.
Both approvals are implemented only within those scopes.

Tables and fields: 4 new business tables; no existing schema changes.
All models retain standard Odoo id (Integer primary key), create_uid/write_uid
(Many2one res.users), create_date/write_date (Datetime) audit columns. Many2one
columns use the stated ondelete behavior. One2many fields are inverse relations,
not additional relation tables. No Many2many relation tables are added.
New model ab_stocktaking_session; new SQL table ab_stocktaking_session.
Before: absent. After:
  name: fields.Char(required=True, readonly=True)
  store_id: fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
  company_id: fields.Many2one('res.company', required=True, readonly=True, ondelete='restrict', index=True)
  document_ids: fields.One2many('ab_stocktaking_document', 'session_id', string='Documents')
Constraints:
  None

New model ab_stocktaking_document; new SQL table ab_stocktaking_document.
Before: absent. After:
  name: fields.Char(required=True, readonly=True, copy=False, index=True)
  session_id: fields.Many2one('ab_stocktaking_session', required=True, readonly=True, ondelete='restrict')
  store_id: fields.Many2one(related='session_id.store_id', store=True, index=True)
  company_id: fields.Many2one(related='session_id.company_id', store=True, index=True)
  correction_id: fields.Many2one('ab_stocktaking_document', readonly=True, ondelete='restrict')
  state: fields.Selection([('draft', 'Draft'), ('ready', 'Ready'), ('posted', 'Posted')], default='draft', required=True, readonly=True, index=True)
  sync_state: fields.Selection([('queued', 'Queued'), ('synced', 'Synced'), ('attention', 'Needs Attention')], readonly=True, copy=False, index=True)
  sync_error: fields.Text(readonly=True, copy=False)
  posted_at: fields.Datetime(readonly=True, copy=False)
  posted_by: fields.Many2one('res.users', readonly=True, ondelete='restrict')
  line_ids: fields.One2many('ab_stocktaking_line', 'document_id', string='Count Lines')
  envelope: fields.Json(readonly=True, copy=False, groups='base.group_system')
  destination: fields.Char(readonly=True, copy=False, groups='base.group_system')
Constraints:
  _name_unique: models.Constraint('UNIQUE(name)', 'Stocktaking identity already exists.')

New model ab_stocktaking_line; new SQL table ab_stocktaking_line.
Before: absent. After:
  document_id: fields.Many2one('ab_stocktaking_document', required=True, readonly=True, ondelete='restrict', index=True)
  store_id: fields.Many2one(related='document_id.store_id', store=True, index=True)
  company_id: fields.Many2one(related='document_id.company_id', store=True, index=True)
  product_id: fields.Many2one('ab_product', required=True, readonly=True, ondelete='restrict')
  group_key: fields.Char(required=True, readonly=True)
  price: fields.Float(string='Price', digits=(16, 6), required=True, readonly=True)
  expiry: fields.Date(string='Expiry', readonly=True)
  expected: fields.Float(string='Expected', digits=(16, 6), required=True, readonly=True)
  counted: fields.Float(string='Counted', digits=(16, 6), readonly=True)
  is_counted: fields.Boolean(string='Count Entered', readonly=True)
  difference: fields.Float(string='Short / Over', digits=(16, 6), compute='_compute_difference')
  baseline: fields.Json(readonly=True, groups='base.group_system')
  allocation_ids: fields.One2many('ab_stocktaking_allocation', 'line_id', string='Batch Allocations')
Constraints:
  _group_unique: models.Constraint('UNIQUE(document_id, group_key)', 'A group may occur once per document.')

New model ab_stocktaking_allocation; new SQL table ab_stocktaking_allocation.
Before: absent. After:
  line_id: fields.Many2one('ab_stocktaking_line', required=True, readonly=True, ondelete='restrict', index=True)
  store_id: fields.Many2one(related='line_id.store_id', store=True, index=True)
  company_id: fields.Many2one(related='line_id.company_id', store=True, index=True)
  source_id: fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict')
  quantity: fields.Float(string='Signed Quantity', digits=(16, 6), required=True, readonly=True)
  active: fields.Boolean(default=True, readonly=True)
  recovery_id: fields.Many2one('ab_stocktaking_allocation', readonly=True, ondelete='restrict', index=True)
  recovery_ids: fields.One2many('ab_stocktaking_allocation', 'recovery_id', string='Recoveries')
  movement_id: fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')
Constraints:
  _nonzero: models.Constraint('CHECK(quantity != 0)', 'An allocation must have a signed quantity.')

Existing shared master models: ab_product, ab_product_source, ab_store, res.users,
res.company and ab_replica_db schemas and existing permissions are unchanged.
Stocktaking stores references to these records; it does not change product prices,
codes, barcodes, pending stages, connection identities or existing master records.

Security categories, privileges, groups and implied membership (all new):
  ab_inventory_stocktaking.category_stocktaking (ir.module.category): name=Stocktaking
  ab_inventory_stocktaking.privilege_stocktaking (res.groups.privilege): name=Stocktaking; category_id=category_stocktaking
  ab_inventory_stocktaking.group_stocktaking_committee (res.groups): name=Stocktaking Committee; privilege_id=privilege_stocktaking; implied_ids=[Command.link(ref('base.group_user'))]
  ab_inventory_stocktaking.group_stocktaking_poster (res.groups): name=Stocktaking Save to Store; privilege_id=privilege_stocktaking; implied_ids=[Command.link(ref('group_stocktaking_committee'))]
No direct user membership or existing group implication is added by this module.
New ACLs:
  ab_inventory_stocktaking.access_stocktaking_session: model=model_ab_stocktaking_session; group=group_stocktaking_committee; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_session_system: model=model_ab_stocktaking_session; group=base.group_system; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_document: model=model_ab_stocktaking_document; group=group_stocktaking_committee; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_document_system: model=model_ab_stocktaking_document; group=base.group_system; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_line: model=model_ab_stocktaking_line; group=group_stocktaking_committee; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_line_system: model=model_ab_stocktaking_line; group=base.group_system; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_allocation: model=model_ab_stocktaking_allocation; group=group_stocktaking_committee; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_allocation_system: model=model_ab_stocktaking_allocation; group=base.group_system; read/write/create/unlink=1/0/0/0
New record rules:
  ab_inventory_stocktaking.rule_stocktaking_session_company: model=model_ab_stocktaking_session; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_session_store: model=model_ab_stocktaking_session; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.inventory_store_ids.ids)]
  ab_inventory_stocktaking.rule_stocktaking_document_company: model=model_ab_stocktaking_document; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_document_store: model=model_ab_stocktaking_document; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.inventory_store_ids.ids)]
  ab_inventory_stocktaking.rule_stocktaking_line_company: model=model_ab_stocktaking_line; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_line_store: model=model_ab_stocktaking_line; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.inventory_store_ids.ids)]
  ab_inventory_stocktaking.rule_stocktaking_allocation_company: model=model_ab_stocktaking_allocation; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_allocation_store: model=model_ab_stocktaking_allocation; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.inventory_store_ids.ids)]
New-model Python authorization: private object capability plus scoped sudo is
required for create/write; unlink always fails. Public workflows validate role,
record, store, active company, state and enrollment before elevation. Header,
line and allocation reads are company/store scoped. Settings access is checked
before lower roles. Read-only ACLs do not grant direct ledger writes.
Field-level restrictions: envelope/destination (Branch) and envelope (Central),
and Branch line baseline are restricted to base.group_system as defined above.

Branch: Committee counts assigned inventory_store_ids. Poster implies Committee
and additionally posts/retries within those stores. All documents in a session
inherit its store/company. Allocation active=False archives superseded proposals.
Delivery uses the existing authenticated destination, original body and identity.

Existing authorization behavior modified (rcarrot approved): ab_inventory only.
Before: no stocktaking-specific prefix guard. After: create with a stocktaking/
header_ref (including context defaults) requires scoped sudo and the private
stocktaking capability; write/unlink reject all such existing movements even for
administrators. Other movement behavior is delegated to super unchanged. No
existing ACL, group, record rule, field definition, table or index is modified.
Owner: ab_inventory_stocktaking/models/inventory.py in this variant. No changes
are owned by Sales, Transfer or Queue Job; their source trees remain unchanged.

Dependencies: New manifest only, before absent, after:
  web
  ab_product
  ab_product_source
  ab_store
  ab_inventory
  ab_sales
  ab_transfer
  queue_job
Reasons: product/catalog and recorded batch evidence; store/company scope;
inventory posting; existing Sales enrollment/connection and stock locks;
Transfer hold checks. Branch additionally uses web for its Owl workspace and
queue_job for committed-record delivery. auto_install: absent (default False).
Hooks: None. New cron jobs: None. New runners: None.

New queue data: queue_channel_stocktaking -> queue_job.channel_root;
queue_function_stocktaking_delivery -> ab_stocktaking_document._deliver, using
that channel and retry pattern {1:60, 5:300, 10:900}. No existing queue records
or runner configuration are modified.

Files changed:
- README.md
- VALIDATION.md
- __init__.py
- __manifest__.py
- allocation.py
- changelog.d
- data/queue_job.xml
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/inventory.py
- models/stocktaking.py
- restricted_changes.d
- security/ir.model.access.csv
- security/record_rules.xml
- security/security_groups.xml
- static/description/icon.png
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml
- views/stocktaking.xml

## Superseding role approval — 2026-12-28

The user explicitly authorized this revised scope with `carrot`: remove the
separate Committee role, retain the existing posting role as Stocktaking Officer
and use it for all counting/posting entry points. The removed group has no
remaining runtime references; Odoo removes its module-owned record on upgrade.
The four existing operational read ACLs now reference group_stocktaking_poster.
Its only implied group is base.group_user. Existing Branch store/company rules
are unchanged. No schema, dependencies or hooks change.

## Broader operator scope approvals — 2026-12-28

The user approved with carrot removing per-user inventory_store_ids restrictions
from stocktaking. All four store rules now use the current replica's enrolled
stores instead of personal assignments. A second explicit carrot approved
all-company access for group_stocktaking_poster, including unassigned and
inactive companies. The four company rules permit that role every company;
Settings administrators without the role retain their former company scope.
Python workspace and workflow checks agree with these rules. Enrollment and
Central delivery validation are unchanged. No new schema, dependencies or hooks.
These scopes supersede the earlier assigned-store/company operator description.

## All-store read/count approval — 2026-12-28

The user approved with carrot retaining the screen and opening every Branch/store
for stocktaking viewing, reading and counting. The four global store rules now
allow Stocktaking Officer every row, matching the already-approved all-company
rules. Posting still checks replica enrollment server-side; the role does not
bypass that check. No fields/tables, hooks or dependencies were added.

## Approved cross-Branch saving — 2026-12-28

The user explicitly requested counting AND saving every Branch from the same
existing screen, then replied carrot to the presented internal additions.
Implementation adds one Branch model/table, ab_stocktaking_remote_operation,
with immutable source/target identity, actor/store/action, request/result, state,
attempts, timestamps (including result acknowledgment) and target-document link.
Remote Stocktaking Service and its integration privilege are defined in security
XML; explicit read ACLs and actor-scoped rules protect the operation model.
Only engine paths create/write operations; normal users cannot edit/delete them.
Receiver execution remains restricted to its own enrolled stores and configured
Central/service identity. No count-screen database fields, hooks or cron added.
The proposed ab_odoo_connect dependency was unnecessary with the module-owned
JSON-2 transport and was omitted from the final manifest; no shared addon changed.
