Current changes before commit:
Commit: Uncommitted. No commit hash, commit author/date or original commit subject exists.
Worktree: Central variant, local, branch dev-migrate19.
Approval evidence: The user replied carrot after the plan's Central tables,
module-owned groups/ACLs/rules and dependencies were presented. The user later
replied rcarrot for the exact stocktaking-only ab_inventory guard described below.
Both approvals are implemented only within those scopes.

Tables and fields: 3 new business tables; no existing schema changes.
All models retain standard Odoo id (Integer primary key), create_uid/write_uid
(Many2one res.users), create_date/write_date (Datetime) audit columns. Many2one
columns use the stated ondelete behavior. One2many fields are inverse relations,
not additional relation tables. No Many2many relation tables are added.
New model ab_stocktaking_document; new SQL table ab_stocktaking_document.
Before: absent. After:
  name: fields.Char(required=True, readonly=True, index=True)
  replica_id: fields.Many2one('ab_replica_db', required=True, readonly=True, ondelete='restrict')
  db_serial: fields.Integer(required=True, readonly=True, index=True)
  source_document: fields.Integer(required=True, readonly=True)
  source_session: fields.Integer(required=True, readonly=True)
  store_id: fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
  company_id: fields.Many2one('res.company', required=True, readonly=True, ondelete='restrict', index=True)
  correction_id: fields.Many2one('ab_stocktaking_document', readonly=True, ondelete='restrict')
  posted_at: fields.Datetime(required=True, readonly=True)
  branch_actor: fields.Integer(required=True, readonly=True)
  received_at: fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)
  state: fields.Selection([('received', 'Received'), ('reconciled', 'Reconciled')], default='received', required=True, readonly=True, index=True)
  reconciled_by: fields.Many2one('res.users', readonly=True, ondelete='restrict')
  reconciled_at: fields.Datetime(readonly=True)
  fingerprint: fields.Char(required=True, readonly=True)
  envelope: fields.Json(required=True, readonly=True, groups='base.group_system')
  line_ids: fields.One2many('ab_stocktaking_line', 'document_id', string='Count Lines')
Constraints:
  _identity_unique: models.Constraint('UNIQUE(db_serial, name)', 'This Branch document already exists.')
  _source_unique: models.Constraint('UNIQUE(db_serial, source_document)', 'This Branch document already exists.')

New model ab_stocktaking_line; new SQL table ab_stocktaking_line.
Before: absent. After:
  document_id: fields.Many2one('ab_stocktaking_document', required=True, readonly=True, ondelete='restrict', index=True)
  store_id: fields.Many2one(related='document_id.store_id', store=True, index=True)
  company_id: fields.Many2one(related='document_id.company_id', store=True, index=True)
  source_line: fields.Integer(required=True, readonly=True)
  db_serial: fields.Integer(related='document_id.db_serial', store=True, index=True)
  product_id: fields.Many2one('ab_product', required=True, readonly=True, ondelete='restrict')
  price: fields.Float(string='Price', digits=(16, 6), required=True, readonly=True)
  expiry: fields.Date(string='Expiry', readonly=True)
  expected: fields.Float(string='Expected', digits=(16, 6), required=True, readonly=True)
  counted: fields.Float(string='Counted', digits=(16, 6), required=True, readonly=True)
  difference: fields.Float(string='Short / Over', digits=(16, 6), compute='_compute_difference')
  allocation_ids: fields.One2many('ab_stocktaking_allocation', 'line_id', string='Batch Allocations')
Constraints:
  _line_unique: models.Constraint('UNIQUE(document_id, source_line)', 'This Branch line already exists.')
  _origin_line_unique: models.Constraint('UNIQUE(db_serial, source_line)', 'This Branch line already exists.')

New model ab_stocktaking_allocation; new SQL table ab_stocktaking_allocation.
Before: absent. After:
  line_id: fields.Many2one('ab_stocktaking_line', required=True, readonly=True, ondelete='restrict', index=True)
  store_id: fields.Many2one(related='line_id.store_id', store=True, index=True)
  company_id: fields.Many2one(related='line_id.company_id', store=True, index=True)
  source_allocation: fields.Integer(required=True, readonly=True)
  db_serial: fields.Integer(related='line_id.db_serial', store=True, index=True)
  branch_movement: fields.Integer(required=True, readonly=True)
  source_id: fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict')
  quantity: fields.Float(string='Signed Quantity', digits=(16, 6), required=True, readonly=True)
  recovery_id: fields.Many2one('ab_stocktaking_allocation', readonly=True, ondelete='restrict', index=True)
  recovery_ids: fields.One2many('ab_stocktaking_allocation', 'recovery_id', string='Recoveries')
  movement_id: fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')
Constraints:
  _nonzero: models.Constraint('CHECK(quantity != 0)', 'An allocation must have a signed quantity.')
  _allocation_unique: models.Constraint('UNIQUE(line_id, source_allocation)', 'This Branch allocation already exists.')
  _origin_allocation_unique: models.Constraint('UNIQUE(db_serial, source_allocation)', 'This Branch allocation already exists.')
  _origin_movement_unique: models.Constraint('UNIQUE(db_serial, branch_movement)', 'This Branch allocation already exists.')

Existing shared master models: ab_product, ab_product_source, ab_store, res.users,
res.company and ab_replica_db schemas and existing permissions are unchanged.
Stocktaking stores references to these records; it does not change product prices,
codes, barcodes, pending stages, connection identities or existing master records.

Security categories, privileges, groups and implied membership (all new):
  ab_inventory_stocktaking.category_stocktaking (ir.module.category): name=Stocktaking
  ab_inventory_stocktaking.privilege_stocktaking (res.groups.privilege): name=Stocktaking; category_id=category_stocktaking
  ab_inventory_stocktaking.group_stocktaking_reconciler (res.groups): name=Central Stocktaking Reconciler; privilege_id=privilege_stocktaking; implied_ids=[Command.link(ref('base.group_user'))]
No direct user membership or existing group implication is added by this module.
New ACLs:
  ab_inventory_stocktaking.access_stocktaking_document: model=model_ab_stocktaking_document; group=group_stocktaking_reconciler; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_document_system: model=model_ab_stocktaking_document; group=base.group_system; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_line: model=model_ab_stocktaking_line; group=group_stocktaking_reconciler; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_line_system: model=model_ab_stocktaking_line; group=base.group_system; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_allocation: model=model_ab_stocktaking_allocation; group=group_stocktaking_reconciler; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_allocation_system: model=model_ab_stocktaking_allocation; group=base.group_system; read/write/create/unlink=1/0/0/0
  ab_inventory_stocktaking.access_stocktaking_document_delivery: model=model_ab_stocktaking_document; group=ab_sales.group_sales_stock_api_poster; read/write/create/unlink=1/0/0/0
New record rules:
  ab_inventory_stocktaking.rule_stocktaking_document_company: model=model_ab_stocktaking_document; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_document_store: model=model_ab_stocktaking_document; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.env['ab_stocktaking_document']._assigned_store_ids())]
  ab_inventory_stocktaking.rule_stocktaking_line_company: model=model_ab_stocktaking_line; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_line_store: model=model_ab_stocktaking_line; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.env['ab_stocktaking_document']._assigned_store_ids())]
  ab_inventory_stocktaking.rule_stocktaking_allocation_company: model=model_ab_stocktaking_allocation; global (no groups); read/write/create/unlink=True/True/True/True; domain=[('company_id', 'in', company_ids)]
  ab_inventory_stocktaking.rule_stocktaking_allocation_store: model=model_ab_stocktaking_allocation; global (no groups); read/write/create/unlink=True/True/True/True; domain=[(1, '=', 1)] if user.has_group('base.group_system') else [('store_id', 'in', user.env['ab_stocktaking_document']._assigned_store_ids())]
New-model Python authorization: private object capability plus scoped sudo is
required for create/write; unlink always fails. Public workflows validate role,
record, store, active company, state and enrollment before elevation. Header,
line and allocation reads are company/store scoped. Settings access is checked
before lower roles. Read-only ACLs do not grant direct ledger writes.
Field-level restrictions: envelope/destination (Branch) and envelope (Central),
and Branch line baseline are restricted to base.group_system as defined above.

Central: Reconciler reads/reconciles only assigned stores and allowed companies.
The new configure_reconciler method is Settings-only; it validates the user/stores
and writes a module-owned ir.config_parameter assignment. No res.users/store
fields or permission records change. The Sales delivery account is denied the
reconcile workflow, even if it also has Reconciler membership. Receive validates
the existing Sales writer role, replica, origin, store/company and batch scope
before scoped sudo. The new API ACL applies only to the new document model.

Existing authorization behavior modified (rcarrot approved): ab_inventory only.
Before: no stocktaking-specific prefix guard. After: create with a stocktaking/
header_ref (including context defaults) requires scoped sudo and the private
stocktaking capability; write/unlink reject all such existing movements even for
administrators. Other movement behavior is delegated to super unchanged. No
existing ACL, group, record rule, field definition, table or index is modified.
Owner: ab_inventory_stocktaking/models/inventory.py in this variant. No changes
are owned by Sales, Transfer or Queue Job; their source trees remain unchanged.

Dependencies: New manifest only, before absent, after:
  ab_product
  ab_product_source
  ab_store
  ab_inventory
  ab_sales
  ab_transfer
Reasons: product/catalog and recorded batch evidence; store/company scope;
inventory posting; existing Sales enrollment/connection and stock locks;
Transfer hold checks. Branch additionally uses web for its Owl workspace and
queue_job for committed-record delivery. auto_install: absent (default False).
Hooks: None. New cron jobs: None. New runners: None.

Files changed:
- README.md
- VALIDATION.md
- __init__.py
- __manifest__.py
- allocation.py
- changelog.d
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
- views/stocktaking.xml

## Superseding review-scope approval — 2026-12-28

The user explicitly requested every store across every company, without user
company assignments or the active-company selector restricting stocktaking
review, then authorized this scope with `carrot`.
The six existing global rules on documents, lines and allocations now allow
the stocktaking reconciler role every row. Non-reviewer company restrictions
and Settings administrator behavior remain scoped as before; non-admin
delivery-only users cannot read unassigned documents. action_reconcile checks
role and normal ORM read access before its existing scoped engine write.
Per-user reconciliation-store configuration and its obsolete Python company
check are removed. Existing XML IDs and ACLs are preserved. Branch delivery
authentication and enrolled store/company validation remain unchanged.
No schema, dependencies or hooks change.

## Approved cross-Branch stocktaking gateway — 2026-12-28

The user replied carrot to the cross-Branch save path, internal operation audit,
technical roles and encrypted connection setup. This Central variant adds
Stocktaking Gateway under an integration privilege. It requires the existing
Sales Stock API posting role and normal enrolled-source validation; it grants
no reconciliation or inventory editing. Configuration is Settings-only and
credentials are encrypted in existing system parameters. No new Central table,
count-screen fields, hooks or cron. The proposed ab_odoo_connect dependency
was unnecessary and omitted; no shared addon was modified.
