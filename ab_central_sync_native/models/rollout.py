"""Enroll a frozen store from identified, already-posted opening documents."""
from decimal import Decimal
import math
from uuid import uuid4

from psycopg2.errors import DeadlockDetected, SerializationFailure
from psycopg2.extras import execute_values

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, UserError, ValidationError

from .operation import digest


class InventoryRollout(models.Model):
    _name = 'ab_inventory_rollout'
    _description = 'Inventory rollout'
    _rec_name = 'store_id'

    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    replica_id = fields.Many2one('ab_replica_db', required=True, ondelete='restrict')
    writer_id = fields.Many2one('res.users', string='Branch API user')
    opening_ids = fields.Many2many('ab_purchase_ob_header', string='Posted openings')
    empty_opening = fields.Boolean(string='Confirmed zero opening')
    disposition = fields.Text(string='Cutoff reconciliation evidence')
    origin = fields.Char(readonly=True)
    report = fields.Json(readonly=True)
    approval = fields.Char(readonly=True)
    seed_digest = fields.Char(readonly=True, copy=False)
    ticket = fields.Char(readonly=True)
    expected = fields.Char(readonly=True)
    opening_physical = fields.Json(readonly=True)
    issue = fields.Text(readonly=True)
    conflicting_origin = fields.Char(readonly=True)
    state = fields.Selection([('waiting', 'Awaiting check-in'), ('review', 'Review'),
                              ('validated', 'Validated'), ('snapshot', 'Awaiting snapshot'),
                              ('ready', 'Ready')], default='waiting', required=True, readonly=True)
    _unique_store = models.Constraint('UNIQUE(store_id)', 'This store already has a rollout.')

    _inputs = {'store_id', 'replica_id', 'writer_id', 'opening_ids', 'empty_opening', 'disposition'}

    @api.model_create_multi
    def create(self, vals_list):
        if any(set(vals) - self._inputs for vals in vals_list):
            raise AccessError(_('Rollout status is maintained by synchronization.'))
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - self._inputs or any(r.seed_digest or r.state in ('snapshot', 'ready') for r in self):
            raise AccessError(_('Rollout status is maintained by synchronization.'))
        reset = dict(approval=False, issue=False)
        if {'store_id', 'replica_id', 'writer_id'} & vals.keys():
            reset.update(origin=False, conflicting_origin=False, report=False, state='waiting', disposition=False)
        else:
            for r in self:
                super(InventoryRollout, r).write(dict(vals, **reset, state='review' if r.report else 'waiting'))
            return True
        return super().write(dict(vals, **reset))

    def _update_status(self, **vals):
        super(InventoryRollout, self).write(vals)

    def _check_scope(self):
        self.ensure_one()
        s = self.store_id
        replicas = self.env['ab_replica_db'].sudo().search([('allowed_sales_store_ids', 'in', s.ids)])
        if (not self.writer_id or replicas != self.replica_id or not s.active or not s.allow_sale or not s.code
                or s not in self.writer_id._central_inventory_stores(self.replica_id)):
            raise ValidationError(_('Check the unique active replica, store and Inventory Writer assignment.'))

    @api.model
    def _finish_fresh_seed(self, store, balances):
        """Called by the trusted central seed job with its independent physical count."""
        store.ensure_one()
        if not self.env.su or not store.active or not store.allow_sale or not store.code:
            raise AccessError(_('Invalid seed store.'))
        if (self.env['ab_inventory']._fields['qty'].type != 'integer'
                or self.env['ab_product_source']._fields['uom_id'].comodel_name != 'ab_product_uom'):
            raise ValidationError(_('Stock conversion requires a product unit of measure.'))
        store.lock_for_update()
        self.env['ab_inventory_process']._lock_stores(store.ids)
        replicas = self.env['ab_replica_db'].search([('allowed_sales_store_ids', 'in', store.ids)])
        if len(replicas) != 1:
            raise ValidationError(_('The seed store must belong to one active replica.'))
        if not isinstance(balances, list) or any(
                not isinstance(row, (tuple, list)) or len(row) != 3 or not isinstance(row[0], str)
                or type(row[1]) is not int or type(row[2]) is not int or min(row[1:]) <= 0 for row in balances):
            raise ValidationError(_('Invalid seed balances.'))
        checksum = digest(sorted(balances))
        row = self.search([('store_id', '=', store.id)])
        if row:
            row.lock_for_update()
            if row.seed_digest == checksum and row.ticket and row.replica_id == replicas:
                return row
        if (store.native_ledger_origin or row and (row.replica_id != replicas or row.state != 'waiting'
                or row.origin or row.report or row.conflicting_origin or row.ticket)):
            raise ValidationError(_('The store already has inventory enrollment history.'))
        if not row:
            row = self.create({'store_id': store.id, 'replica_id': replicas.id})
        row._fresh_seed_facts(checksum)
        row._update_status(seed_digest=checksum, writer_id=False, issue=False)
        return row

    def _fresh_seed_facts(self, checksum):
        store = self.store_id
        if self.env['ab_central_sync_operation'].with_context(active_test=False).search_count(
                [('store_id', '=', store.id), ('direction', '=', 'in')], limit=1):
            raise ValidationError(_('The store already has inventory enrollment history.'))
        moves = self.env['ab_inventory'].search([('store_id', '=', store.id)], order='id')
        totals, annotations, references = {}, [], set()
        for move in moves:
            source = move.source_id
            product = source.product_id
            reference = (move.model_ref, move.res_id)
            if (move.status != 'saved' or not move.qty or not move.res_id or reference in references
                    or move.native_source_unit_id or not source or not product.active or product.is_service
                    or not product.code or product.uom_id not in product.uom_ids
                    or not all(math.isfinite(n) and n > 0 for n in
                               (source.basis_box_factor, source.basis_unit_factor, source.basis_physical_per_box))
                    or not all(math.isfinite(n) and n >= 0 for n in (source.price, source.unit_cost))):
                raise ValidationError(_('Review opening movement %s and its product, batch, quantity, cost and expiry.', move.id))
            product._stock_unit_factor(source.uom_id)
            native = (Decimal(move.qty) * Decimal(str(source.basis_box_factor))
                      / Decimal(str(source.basis_physical_per_box))).quantize(Decimal('.00000001'))
            if self.env['ab_inventory_process']._store_amount(source, native)[0] != move.qty:
                raise ValidationError(_('Opening movement %s cannot round-trip to physical units.', move.id))
            references.add(reference)
            annotations.append((move.id, source.uom_id.id, float(native)))
            totals[source] = totals.get(source, 0) + move.qty
        expected = []
        for source, quantity in totals.items():
            if quantity < 0 or quantity and (not source.no_expiry and not source.exp_date
                                             or source.exp_date and source.exp_date < fields.Date.today()):
                raise ValidationError(_('Review seed batch %s and its quantity and expiry.', source.id))
            if quantity:
                expected.append((source.product_id.code, source.id, quantity))
        codes = set(moves.source_id.product_id.mapped('code'))
        if len(codes) != self.env['ab_product'].with_context(active_test=False).search_count([('code','in',list(codes))]):
            raise ValidationError(_('Opening product codes must be unique across both catalogs.'))
        if digest(sorted(expected)) != checksum:
            raise ValidationError(_('Posted movements differ from the completed seed by product or batch.'))
        return annotations, expected

    def _start_fresh(self, user, origin):
        store = self.store_id
        store.lock_for_update()
        self.lock_for_update()
        if (not self.seed_digest or self.state != 'waiting' or self.origin or self.report or self.conflicting_origin
                or self.ticket or store.native_ledger_origin or self.writer_id and self.writer_id != user):
            raise ValidationError(_('The store already has inventory enrollment history.'))
        if self.search_count([('origin', '=', origin), ('replica_id', '!=', self.replica_id.id)], limit=1):
            raise AccessError(_('This branch identity is already enrolled on another replica.'))
        self._update_status(writer_id=user.id, origin=origin)
        self._check_scope()
        self.env['ab_inventory_process']._lock_stores(store.ids)
        annotations, expected = self._fresh_seed_facts(self.seed_digest)
        self._activate_ledger(0, self.seed_digest, annotations, expected)

    def _ack_fresh(self, origin, proof):
        self.lock_for_update()
        self._check_scope()
        if (not self.seed_digest or self.origin != origin or self.state not in ('snapshot', 'ready')
                or proof != {'ticket': self.ticket, 'digest': self.expected}):
            raise ValidationError(_('The branch snapshot differs from the approved opening.'))
        if self.state != 'ready':
            self._update_status(state='ready', issue=False)

    def _checkin(self, origin, report, proof):
        self.ensure_one()
        self.lock_for_update()
        self._check_scope()
        if self.sudo().search_count([('origin','=',origin),('replica_id','!=',self.replica_id.id)], limit=1):
            raise AccessError(_('This branch identity is already enrolled on another replica.'))
        if self.origin and self.origin != origin:
            raise AccessError(_('The branch database identity differs from the checked-in branch.'))
        if (not isinstance(report, dict) or any(type(report.get(k)) is not int or report[k] < 0
                for k in ('serial', 'revision', 'watermark', 'unresolved', 'history'))
                or not isinstance(report.get('journal'), str) or len(report['journal']) != 64):
            raise ValidationError(_('Invalid branch cutoff report.'))
        review = report.get('review_operations')
        if (not isinstance(review, list) or len(review) != report['unresolved']
                or any(not isinstance(entry, str) or not entry.partition(' ')[0].isdigit() for entry in review)
                or (proof and not isinstance(proof, dict))):
            raise ValidationError(_('Invalid branch cutoff report.'))
        if self.state in ('snapshot', 'ready'):
            if self.state == 'snapshot':
                if any(report[k] != self.report[k] for k in ('serial','journal','history')):
                    raise ValidationError(_('Branch transactions changed after the approved cutoff.'))
                if proof and proof.get('ticket') == self.ticket and proof.get('digest') == self.expected:
                    self._update_status(state='ready', issue=False)
                elif proof:
                    self._update_status(issue=_('The branch snapshot differs from the approved opening.'))
        elif self.report != report or self.origin != origin:
            self._update_status(report=report, origin=origin, state='review', approval=False,
                                disposition=False, issue=False)

    def _opening(self):
        self._check_scope()
        store = self.store_id
        if self.env['ab_product_source']._fields['uom_id'].comodel_name != 'ab_product_uom':
            raise ValidationError(_('Stock conversion requires a product unit of measure.'))
        if self.seed_digest:
            raise ValidationError(_('Waiting for the fresh branch to download central stock.'))
        if self.conflicting_origin:
            raise ValidationError(_('Resolve the conflicting branch identity before activation.'))
        if not self.report or not self.origin:
            raise ValidationError(_('Waiting for the authenticated branch cutoff report.'))
        if self.env['ab_central_sync_operation'].sudo().with_context(active_test=False).search_count([
                ('store_id','=',store.id), ('direction','=','in'), '|',
                ('origin','!=',self.origin), ('serial','>',self.report['serial'])], limit=1):
            raise ValidationError(_('The central journal differs from the frozen branch cutoff.'))
        if self.env['ab_purchase_header'].sudo().search_count([
                ('store_id','=',store.id), ('status','=','pending'), ('branch_receipt_key','=',False)], limit=1):
            raise ValidationError(_('Reconcile pending purchase invoices without a branch receipt reference.'))
        entries = self.report.get('review_operations', [])
        dispositions = {line.partition('=')[0].strip() for line in (self.disposition or '').splitlines()
                        if line.partition('=')[2].strip()}
        if self.report['unresolved'] != len(entries) or any(
                entry.split(' ', 1)[0] not in dispositions for entry in entries):
            raise ValidationError(_('Record a disposition as serial = resolution for every outstanding operation.'))
        if (self.report['unresolved'] or self.report['history']) and not (self.disposition or '').strip():
            raise ValidationError(_('Document the disposition of pre-cutoff stock and outstanding business events.'))
        if store.native_ledger_origin:
            raise ValidationError(_('This store already has a native ledger.'))
        docs = self.opening_ids
        if bool(docs) == self.empty_opening or any(
                d.store_id != store or d.status != 'saved' or not d.active or not d.line_ids for d in docs):
            raise ValidationError(_('Select posted openings for this store or confirm a zero opening.'))
        moves = self.env['ab_inventory'].sudo().search([('store_id', '=', store.id)], order='id')
        headers = {h.id:(h.model_ref,h.res_id,h.header_ref) for h in
                   self.env['ab_inventory_header'].sudo().browse(moves.mapped('header_id')).exists()}
        lines = {line.id: line for line in docs.line_ids}
        if len(moves) != len(lines):
            raise ValidationError(_('The store movements differ from the selected opening lines.'))
        expected, annotations, facts = [], [], []
        for move in moves:
            line = lines.pop(move.res_id, None)
            src = move.source_id
            p = src.product_id
            if (not line or move.model_ref != 'ab_purchase_ob_line' or move.status != 'saved'
                    or headers.get(move.header_id) != (line.header_id._name, line.header_id.id, move.header_ref)
                    or line.source_id != src or move.qty <= 0 or move.native_source_unit_id
                    or not p.active or p.is_service or not p.code or p.uom_id not in p.uom_ids
                    or not all(math.isfinite(n) and n > 0 for n in
                               (src.basis_box_factor, src.basis_unit_factor, src.basis_physical_per_box))
                    or not all(math.isfinite(n) and n >= 0 for n in (src.price, src.unit_cost))
                    or (not src.no_expiry and not src.exp_date)
                    or (src.exp_date and src.exp_date < fields.Date.today())
                    or src._to_physical(line.qty) != move.qty):
                raise ValidationError(_('Review opening movement %s and its product, batch, quantity, cost and expiry.', move.id))
            p._stock_unit_factor(src.uom_id)
            native = (Decimal(move.qty) * Decimal(str(src.basis_box_factor))
                      / Decimal(str(src.basis_physical_per_box))).quantize(Decimal('.00000001'))
            if self.env['ab_inventory_process']._store_amount(src, native)[0] != move.qty:
                raise ValidationError(_('Opening movement %s cannot round-trip to physical units.', move.id))
            expected.append((p.code, src.id, move.qty))
            annotations.append((move.id, src.uom_id.id, float(native)))
            facts.append((line.id, move.id, move.qty, src.basis_box_factor, src.basis_physical_per_box,
                          src.basis_unit_factor, src.uom_id.id, src.price, src.unit_cost, str(src.exp_date)))
        if len({row[1] for row in expected}) != len(expected):
            raise ValidationError(_('An opening batch appears on multiple lines.'))
        codes = set(moves.source_id.product_id.mapped('code'))
        if len(codes) != self.env['ab_product'].sudo().with_context(active_test=False).search_count([('code','in',list(codes))]):
            raise ValidationError(_('Opening product codes must be unique across both catalogs.'))
        checksum = digest(sorted(expected))
        approval = digest([store.id, self.writer_id.id, self.replica_id.id, self.origin, self.report,
                           sorted(docs.ids), self.empty_opening, self.disposition, facts, checksum])
        return approval, checksum, annotations, expected

    def action_reset_checkin(self):
        self.check_access('write')
        if not self.env.user.has_group('base.group_system') or any(r.ticket for r in self):
            raise AccessError(_('Only unactivated stores can reset their branch check-in.'))
        self.lock_for_update()
        self._update_status(origin=False, conflicting_origin=False, report=False, approval=False,
                            state='waiting', disposition=False, issue=False)

    def action_validate(self):
        return self._batch(False)

    def action_activate(self):
        return self._batch(True)

    def _batch(self, activate):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can activate inventory.'))
        self.check_access('write')
        # A successful store remains committed if a different store fails validation.
        busy = []
        for row in self.sorted('id'):
            for attempt in range(3):
                try:
                    with self.env.registry.cursor() as cr:
                        target = row.with_env(api.Environment(cr, self.env.uid, dict(self.env.context)))
                        target.check_access('write')
                        target.lock_for_update()
                        if not target.seed_digest and target.state not in ('snapshot', 'ready'):
                            try:
                                with cr.savepoint():
                                    target._process(activate)
                            except LockError:
                                raise
                            except UserError as exc:
                                target._update_status(issue=str(exc), approval=False,
                                                      state='review' if target.report else 'waiting')
                        cr.commit()
                    break
                except (ConcurrencyError, DeadlockDetected, SerializationFailure, LockError):
                    if attempt == 2:
                        busy.append(row.store_id.code)
        self.invalidate_recordset()
        if busy:
            return {'type':'ir.actions.client', 'tag':'display_notification', 'params':{
                'message':_('Retry busy stores: %s', ', '.join(busy)), 'type':'warning', 'sticky':True}}
        return {'type':'ir.actions.client', 'tag':'reload'}

    def _process(self, activate):
        store = self.store_id
        store.lock_for_update()
        if store.sudo().live_replica_id:
            return
        approval, checksum, annotations, expected = self._opening()
        if not activate:
            self._update_status(approval=approval, state='validated', issue=False)
            return
        if approval != self.approval or self.state != 'validated':
            raise ValidationError(_('Validate the current opening and cutoff before activation.'))
        env = self.sudo().env
        env['ab_inventory_process']._lock_stores(store.ids)
        self._activate_ledger(self.report['serial'], checksum, annotations, expected)

    def _activate_ledger(self, serial, checksum, annotations, expected):
        store = self.store_id
        env = self.sudo().env
        # The existing movement write guard protects posted movements. Only these
        # two derived fields are initialized, after matching every source line.
        if annotations:
            execute_values(env.cr._obj, """UPDATE ab_inventory m SET native_source_unit_id=v.unit,
                native_reference_qty=v.qty FROM (VALUES %s) v(id,unit,qty) WHERE m.id=v.id""", annotations)
            env['ab_inventory'].invalidate_model(['native_source_unit_id','native_reference_qty'])
        env['ab_store_native_ledger'].create({'store_id': store.id, 'origin': self.origin,
            'start_serial': serial, 'rollout_id': self.id})
        store.invalidate_recordset(['native_ledger_origin', 'native_ledger_start_serial', 'rollout_id'])
        backend = env['ab_sales_backend'].search([('store_id','=',store.id)])
        if backend:
            backend.write({'backend':'native'})
        else:
            env['ab_sales_backend'].create({'store_id':store.id,'backend':'native'})
        baseline = {}
        for code, source_id, physical in expected:
            baseline.setdefault(code, {})[str(source_id)] = physical
        self._update_status(ticket=str(uuid4()), expected=checksum, opening_physical=baseline,
                            state='snapshot', issue=False)


class RolloutReplica(models.Model):
    _inherit = 'ab_replica_db'

    def action_prepare_inventory_rollout(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can activate inventory.'))
        self.check_access('read')
        rollout = self.env['ab_inventory_rollout']
        for replica in self.filtered('active'):
            for store in replica._sync_stores().filtered(lambda s: s.active and s.allow_sale):
                if store.company_id not in self.env.companies:
                    continue
                store.lock_for_update()
                if store.native_ledger_origin or rollout.search_count([('store_id','=',store.id)]):
                    continue
                docs = self.env['ab_purchase_ob_header'].search([('store_id','=',store.id),('status','=','saved')])
                rollout.create({'store_id':store.id, 'replica_id':replica.id,
                                'writer_id':replica.central_purchase_user_id.id,
                                'opening_ids':[fields.Command.set(docs.ids)]})
        action = self.env['ir.actions.actions']._for_xml_id('ab_central_sync_native.rollout_action')
        action['domain'] = [('replica_id', 'in', self.ids)]
        return action
