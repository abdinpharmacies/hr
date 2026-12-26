"""Durable callcenter bills and branch-isolated status refresh."""
from copy import deepcopy
from contextlib import contextmanager
import logging
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .ab_sales_branch_rpc_config import BranchBeforeDispatch, STATUS_POLL_TIMEOUT

_logger = logging.getLogger(__name__)
_CC_WORKFLOW = object()


class BillAccess(models.Model):
    _inherit = 'res.users'

    def _ab_sales_bill_domain(self, prefix=''):
        self.ensure_one()
        # Historical bills remain visible when a branch stops accepting new sales.
        domain = fields.Domain.TRUE
        if self.has_group('base.group_system') or self.has_group('ab_sales.group_ab_sales_manager'):
            return list(domain)
        departments = self.sudo().ab_department_ids
        stores = departments.store_id | self.sudo().ab_employee_ids.department_id.store_id
        if stores:
            domain &= fields.Domain(prefix + 'store_id', 'in', stores.ids)
        elif not self.has_group('ab_sales.group_call_center'):
            domain &= fields.Domain.FALSE
        own_callcenter_records = (
            fields.Domain(prefix + 'is_callcenter_order', '=', True)
            & fields.Domain(prefix + 'create_uid', '=', self.id)
        )
        return list(domain | own_callcenter_records)


class LocalSales(models.Model):
    _inherit = 'ab_sales_header'

    status = fields.Selection(selection_add=[('unknown', 'Unknown'), ('rejected', 'Rejected')],
                              ondelete={'unknown': 'set default', 'rejected': 'set default'})
    branch_submission_payload = fields.Json(string='Branch Submission Payload', readonly=True, copy=False,
                                           groups='base.group_system')
    branch_header_id = fields.Integer(string='Branch Bill ID', readonly=True, copy=False)
    branch_cashier_entry_id = fields.Integer(string='Branch Cashier Entry ID', readonly=True, copy=False)
    branch_stock_sync_state = fields.Char(string='Branch Stock Sync State', readonly=True, copy=False)
    branch_request_revision = fields.Integer(string='Request Revision', default=1, readonly=True, copy=False)
    branch_replacement_token = fields.Char(string='Replacement Draft Token', readonly=True, copy=False,
                                           groups='base.group_system')
    branch_rejection_editable = fields.Boolean(string='Confirmed Editable Rejection', readonly=True, copy=False,
                                               groups='base.group_system')
    local_bill_storage = fields.Boolean(compute='_compute_local_bill_storage')
    branch_submission_started = fields.Boolean(string='Branch Submission Started', readonly=True, copy=False)

    def _compute_notice_header_ids(self):
        super()._compute_notice_header_ids()
        ReturnHeader = self.env['ab_sales_return_header']
        for record in self:
            if record.branch_header_id and ReturnHeader.has_access('read'):
                record.notice_header_ids |= ReturnHeader.search(
                    fields.Domain('origin_header_id', '=', record.id)
                    & fields.Domain('store_id', '=', record.store_id.id))

    def action_open_sales_return(self):
        self.ensure_one()
        self.check_access('read')
        if self.status != 'saved' or self.eplus_serial or not self.branch_header_id:
            raise UserError(_('Select a settled branch sale first.'))
        ReturnHeader = self.env['ab_sales_return_header']
        return_header = ReturnHeader.search(
            fields.Domain('origin_header_id', '=', self.id)
            & fields.Domain('store_id', '=', self.store_id.id)
            & fields.Domain('branch_contract_version', '=', 2)
            & fields.Domain('status', 'in', ('prepending', 'unknown', 'pending', 'rejected')), limit=1,
        )
        if not return_header:
            return_header = ReturnHeader._create_callcenter_order(
                {'store_id': self.store_id.id, 'origin_header_id': self.id})
            return_header._write_return_state({'branch_contract_version': 2})
        if return_header.status == 'prepending' and not return_header.sudo().branch_submission_payload:
            return return_header.with_context(curr_target='new').action_load_lines()
        return {'type': 'ir.actions.act_window', 'res_model': return_header._name, 'res_id': return_header.id,
                'view_mode': 'form', 'target': 'new'}

    def _compute_local_bill_storage(self):
        for record in self:
            record.local_bill_storage = True

    def _branch_records(self):
        return self.with_context(_ab_callcenter_workflow=_CC_WORKFLOW)

    def _branch_internal(self):
        return self.env.context.get('_ab_callcenter_workflow') is _CC_WORKFLOW

    def _write_branch_state(self, vals):
        return self._branch_records().write(vals)

    def _lock_branch_bill(self):
        if not self:
            return
        self.check_access('write')
        names = ['status', 'pos_client_token', 'store_id', 'branch_submission_started',
                 'branch_submission_payload', 'branch_request_revision', 'eplus_serial', 'branch_header_id',
                 'branch_correction', 'branch_submission_history', 'branch_replacement_token', 'branch_rejection_editable']
        self.flush_recordset(names)
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute('SELECT id FROM ab_sales_header WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT',
                                    (tuple(sorted(self.ids)),))
        except Exception as error:
            raise UserError(_('This bill is being submitted. Retry shortly using the same bill.')) from error
        self.invalidate_recordset(names)

    @contextmanager
    def _branch_attempt(self):
        self.ensure_one()
        self.check_access('write')
        with self.env.registry.cursor() as lock_cr:
            lock_cr.execute('SELECT pg_try_advisory_lock(%s, %s)', (190810, self.id))
            if not lock_cr.fetchone()[0]:
                raise UserError(_('This bill is being submitted. Retry shortly using the same bill.'))
            try:
                self._lock_branch_bill()
                self.invalidate_recordset()
                self.line_ids.invalidate_recordset()
                yield
            finally:
                lock_cr.execute('SELECT pg_advisory_unlock(%s, %s)', (190810, self.id))

    @api.model_create_multi
    def create(self, vals_list):
        if not self._branch_internal():
            for vals in vals_list:
                if (vals.get('status', 'prepending') != 'prepending' or any(vals.get(name) for name in
                        ('eplus_serial', 'branch_header_id', 'branch_cashier_entry_id', 'branch_stock_sync_state',
                         'branch_submission_started', 'branch_submission_payload',
                         'branch_correction', 'branch_submission_history', 'branch_replacement_token', 'branch_rejection_editable'))
                        or vals.get('branch_request_revision', 1) != 1):
                    raise UserError(_('Callcenter bills must start in PrePending status.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self._branch_internal():
            self._lock_branch_bill()
            protected = {'status', 'eplus_serial', 'branch_submission_payload', 'branch_submission_started',
                         'branch_header_id', 'branch_cashier_entry_id', 'branch_stock_sync_state',
                         'branch_request_revision', 'push_state', 'push_message',
                         'branch_correction', 'branch_submission_history', 'branch_replacement_token', 'branch_rejection_editable'}
            for record in self:
                if any(record[name] != value for name, value in vals.items() if name in protected):
                    raise AccessError(_('Branch submission metadata is read-only.'))
                if record.branch_submission_started:
                    for name in ('store_id', 'pos_client_token', 'active'):
                        if name in vals and vals[name] != (record[name].id if name == 'store_id' else record[name]):
                            raise UserError(_('The submitted bill identity cannot be changed.'))
                    if any(
                            (record[name].id if record._fields[name].type == 'many2one' else record[name]) != value
                            for name, value in vals.items()):
                        raise UserError(_('This bill is locked until its branch submission is resolved. Use Retry.'))
        return super().write(vals)

    def copy(self, default=None):
        if any(self.mapped('pos_client_token')):
            raise UserError(_('The submitted bill identity cannot be changed.'))
        return super().copy(default=default)

    def unlink(self):
        raise UserError(_('Archive callcenter bills instead of deleting them.'))

    def _branch_submission_in_progress(self):
        """Probe the same session lock used by submission, without waiting."""
        self.ensure_one()
        self.check_access('read')
        with self.env.registry.cursor() as lock_cr:
            lock_cr.execute('SELECT pg_try_advisory_lock(%s, %s)', (190810, self.id))
            acquired = lock_cr.fetchone()[0]
            if acquired:
                lock_cr.execute('SELECT pg_advisory_unlock(%s, %s)', (190810, self.id))
            return not acquired

    def _branch_result(self):
        self.ensure_one()
        accepted = self.status in ('pending', 'saved')
        version = (self.sudo().branch_submission_payload or {}).get('_branch_contract_version',
                                                                         1 if self.branch_submission_started else 2)
        return {'submission_guard_version': version, 'callcenter_submission': True,
                # The existing employee-access wrapper logs success for this flag.
                # Unresolved outcomes use the guard contract and the RPC error log.
                'remote_callcenter': accepted, 'local_header_id': self.id,
                'branch_header_id': self.branch_header_id, 'remote_header_id': self.branch_header_id,
                'token': self.pos_client_token, 'request_revision': self.branch_request_revision,
                'status': self.status, 'eplus_serial': self.eplus_serial,
                'cashier_entry_id': self.branch_cashier_entry_id,
                'stock_sync_state': self.branch_stock_sync_state,
                'message': self.push_message or '', 'submission_attempted': self.branch_submission_started, 'can_edit': not self.branch_submission_started and self.status == 'prepending',
                'can_retry': version == 2 and self.status in ('unknown', 'rejected') and not self.sudo().branch_replacement_token,
                'replacement_token': self.sudo().branch_replacement_token or False,
                'can_restore_draft': version == 2 and self.status == 'rejected' and not self.eplus_serial
                    and self.sudo().branch_rejection_editable, 'duplicate_token': False}

    def _apply_branch_response(self, response, config):
        self.ensure_one()
        config._validate_identity(response)
        if (self.sudo().branch_submission_payload or {}).get('_branch_contract_version') == 2:
            if (response.get('contract_version') != 2 or response.get('token') != self.pos_client_token
                    or type(response.get('request_revision')) is not int
                    or response['request_revision'] != self.branch_request_revision
                    or response.get('status') not in ('unknown', 'rejected', 'pending', 'saved')
                    or type(response.get('branch_sale_id')) is not int or response['branch_sale_id'] < 0
                    or type(response.get('cashier_entry_id')) is not int or response['cashier_entry_id'] < 0):
                raise UserError(_('The branch returned invalid invoice status.'))
            status = response['status']
            remote_id = response['branch_sale_id']
            cashier_id = response['cashier_entry_id']
            if ((status in ('pending', 'saved') and remote_id <= 0)
                    or (status == 'saved' and cashier_id <= 0)
                    or (self.branch_header_id and remote_id != self.branch_header_id)
                    or (self.status in ('pending', 'saved') and status in ('unknown', 'rejected'))
                    or (self.status == 'saved' and status != 'saved')):
                raise UserError(_('The branch returned invalid invoice status.'))
            self.sudo()._write_branch_state({
                'branch_header_id': remote_id, 'branch_cashier_entry_id': cashier_id,
                'branch_stock_sync_state': response.get('stock_sync_state') or False,
                'branch_rejection_editable': status == 'rejected' and response.get('can_edit') is True,
                'status': status, 'push_state': 'success' if status in ('pending', 'saved') else 'error',
                'push_message': str(response.get('message') or ''),
            })
            return
        if (response.get('submission_guard_version') != 1 or response.get('token') != self.pos_client_token
                or type(response.get('request_revision')) is not int
                or response['request_revision'] != self.branch_request_revision
                or response.get('status') not in ('unknown', 'rejected', 'pending', 'saved')
                or type(response.get('branch_header_id')) is not int or response['branch_header_id'] < 0
                or type(response.get('eplus_serial')) is not int or response['eplus_serial'] < 0):
            raise UserError(_('The branch returned invalid invoice status.'))
        status, remote_id, serial = response['status'], response['branch_header_id'], response['eplus_serial']
        if ((status in ('pending', 'saved') and (remote_id <= 0 or serial <= 0))
                or (status in ('unknown', 'rejected') and serial != 0)
                or (self.branch_header_id and remote_id != self.branch_header_id)
                or (self.eplus_serial and serial != self.eplus_serial)
                or (self.status in ('pending', 'saved') and status in ('unknown', 'rejected'))
                or (self.status == 'saved' and status != 'saved')):
            raise UserError(_('The branch returned invalid invoice status.'))
        self.sudo()._write_branch_state({'branch_header_id': remote_id, 'eplus_serial': serial,
            'branch_rejection_editable': status == 'rejected' and response.get('can_edit') is True,
            'status': status, 'push_state': 'success' if status in ('pending', 'saved') else 'error',
            'push_message': str(response.get('message') or '')})

    def action_submit(self):
        return self.action_retry_branch_submission()

    def action_retry_branch_submission(self):
        self.ensure_one()
        self.check_access('write')
        if not self.sudo().branch_submission_payload:
            raise UserError(_('This bill has no stored branch submission request.'))
        payload = deepcopy(self.sudo().branch_submission_payload)
        if payload.get('_branch_contract_version') != 2:
            raise UserError(_('This historical request requires manual reconciliation on the branch.'))
        self.env['ab_sales_pos_api']._pos_submit_to_branch_rpc(dict(payload, submission_guard_version=2))
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    @api.model
    def refresh_bill_statuses(self, domain=None):
        domain = fields.Domain(domain or []).optimize(self).map_conditions(
            lambda c: fields.Domain.TRUE if c.field_expr == 'status' else c)
        records = self.search(domain & (fields.Domain('status', 'in', ('prepending', 'unknown', 'rejected', 'pending'))
                               | (fields.Domain('status', '=', 'saved')
                                  & fields.Domain('branch_stock_sync_state', 'in', ('queued', 'attention'))))
                              & fields.Domain('branch_submission_started', '=', True)
                              & fields.Domain('is_callcenter_order', '=', True))
        native_ids = records.sudo().filtered(lambda bill:
            (bill.branch_submission_payload or {}).get('_branch_contract_version') == 2).ids
        records = records.browse(native_ids)
        records = records.filtered(lambda bill: not bill._branch_submission_in_progress())
        if not records:
            return {'unavailable_branches': []}
        return {'unavailable_branches': records._refresh_local_bill_statuses()}

    def _refresh_local_bill_statuses(self):
        self.check_access('read')
        errors = []
        client = self.env['ab_sales_branch_client']
        for store in self.store_id:
            bills = self.filtered(lambda h: h.store_id == store and h.branch_submission_started
                                  and not h.sudo().branch_replacement_token
                                  and (h.status in ('prepending', 'unknown', 'rejected', 'pending')
                                       or (h.status == 'saved' and h.branch_stock_sync_state in ('queued', 'attention'))))
            if not bills:
                continue
            legacy = bills.sudo().filtered(lambda bill:
                (bill.branch_submission_payload or {}).get('_branch_contract_version') != 2)
            native = bills - bills.browse(legacy.ids)
            config = self.env['ab_sales_branch_rpc_config'].sudo().search(
                fields.Domain('store_id', '=', store.id) & fields.Domain('active', '=', True), limit=1)
            if not config and not native:
                continue
            try:
                with self.env.cr.savepoint():
                    if config and legacy:
                        target = config._native_destination()
                        legacy_target = {**{name: value for name, value in target.items()
                                             if name in ('_branch_db_serial', '_branch_rpc_url', '_branch_rpc_db')},
                                         '_branch_store_serial': int(store.eplus_serial)}
                        for bill in legacy:
                            if all((bill.branch_submission_payload or {}).get(name) == value
                                   for name, value in legacy_target.items()):
                                try:
                                    with self.env.cr.savepoint():
                                        result = config._legacy_sale_status(bill.pos_client_token)
                                        if result.get('submission_guard_version') == 1:
                                            bill._lock_branch_bill()
                                            bill._apply_branch_response(result, config)
                                except (AccessError, UserError):
                                    errors.append(_('%s: historical requests require manual branch reconciliation.')
                                                  % store.display_name)
                    if not native:
                        continue
                    config = client._config(store)
                    target = config._native_destination()
                    bills = native
                    mismatched = bills.sudo().filtered(lambda bill: any(
                        (bill.branch_submission_payload or {}).get(name) != value
                        for name, value in target.items()))
                    if mismatched:
                        errors.append('%s [%s]: %s' % (
                            store.display_name, ', '.join(map(str, sorted(mismatched.ids))),
                            _('The branch database changed. Reconcile the original request before retrying.')))
                        bills -= bills.browse(mismatched.ids)
                    if not bills:
                        continue
                    if not config._status_poll_allowed():
                        errors.append(_('%s: status refresh unavailable; showing local bills.') % store.display_name)
                        continue
                    by_token = {bill.pos_client_token: bill for bill in bills}
                    tokens = sorted(by_token)
                    for offset in range(0, len(tokens), 200):
                        batch = tokens[offset:offset + 200]
                        response = config._native_call('get_document_statuses_v2',
                                                       request_timeout=STATUS_POLL_TIMEOUT, tokens=batch)
                        config._validate_identity(response)
                        if not isinstance(response.get('data'), list):
                            raise UserError(_('The branch returned invalid invoice status.'))
                        seen = set()
                        for row in response['data']:
                            if not isinstance(row, dict) or row.get('token') not in batch or row['token'] in seen:
                                raise UserError(_('The branch returned invalid invoice status.'))
                            seen.add(row['token'])
                            if row.get('state') == 'not_found':
                                continue
                            bill = by_token[row['token']]
                            try:
                                bill.sudo()._lock_branch_bill()
                            except UserError:
                                continue
                            if row.get('request_revision') != bill.branch_request_revision:
                                continue  # Older observations cannot unlock a corrected attempt.
                            bill._apply_branch_response(row, config)
                    config._status_poll_succeeded()
            except Exception:
                if config:
                    config._status_poll_failed()
                _logger.warning('Bill status refresh failed for store %s; local bills retained.', store.id,
                                exc_info=True)
                errors.append(_('%s: status refresh unavailable; showing local bills.') % store.display_name)
        return errors

    def _compute_store_server_online(self):
        for record in self:
            record.store_server_online = False


class LocalSaleLines(models.Model):
    _inherit = 'ab_sales_line'

    @api.depends('product_id', 'product_id.default_price')
    def _compute_sell_price(self):
        editable = self.filtered(lambda line: not line.header_id.branch_submission_started)
        return super(LocalSaleLines, editable)._compute_sell_price()

    @api.constrains('sell_price', 'product_id', 'inventory_json', 'uom_id')
    def _check_sell_price_in_available_prices(self):
        # Frozen prices were validated at creation; catalog changes cannot reprice history.
        editable = self.filtered(lambda line: not line.header_id.branch_submission_started)
        return super(LocalSaleLines, editable)._check_sell_price_in_available_prices()

    def _branch_records(self):
        return self.with_context(_ab_callcenter_workflow=_CC_WORKFLOW)

    def _check_branch_lines(self, targets):
        if self.env.context.get('_ab_callcenter_workflow') is _CC_WORKFLOW:
            return
        targets._lock_branch_bill()
        if any(h.branch_submission_started for h in targets):
            raise UserError(_('This bill is locked until its branch submission is resolved. Use Retry.'))
        if targets:
            # A parent version detects line edits committed after an attempt's
            # repeatable-read snapshot, before the durable Unknown commit.
            targets._write_branch_state({'write_date': fields.Datetime.now()})

    def write(self, vals):
        self._check_branch_lines(self.header_id | self.env['ab_sales_header'].browse(vals.get('header_id') or []))
        if 'header_id' in vals and any(h.branch_submission_started for h in self.header_id):
            raise UserError(_('The submitted bill identity cannot be changed.'))
        return super().write(vals)

    def unlink(self):
        self._check_branch_lines(self.header_id)
        return super().unlink()

    @api.model_create_multi
    def create(self, vals_list):
        headers = self.env['ab_sales_header'].browse([v['header_id'] for v in vals_list if v.get('header_id')])
        self._check_branch_lines(headers)
        return super().create(vals_list)


class LocalSubmission(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _replace_branch_bill(self, header, payload):
        values = self._pos_submission_header_vals(payload)
        for name in ('status', 'eplus_serial', 'pos_client_token', 'store_id', 'branch_submission_payload',
                     'branch_submission_started', 'branch_request_revision', 'branch_header_id', 'push_state', 'push_message'):
            values.pop(name, None)
        header._branch_records().write(values)
        header.line_ids._branch_records().unlink()
        if 'applied_program_ids' in header._fields:
            header._branch_records().write({'applied_program_ids': [fields.Command.clear()]})
        line_values = []
        for source in payload.get('lines') or []:
            vals = self._pos_editable_line_vals(source)
            product = self.env['ab_product'].browse(int(vals.get('product_id') or 0)).exists()
            vals.update(header_id=header.id, uom_id=self._pos_line_uom_id(product, vals.get('uom_id')),
                        qty_str=vals.get('qty_str') or '1')
            line_values.append(vals)
        self.env['ab_sales_line'].with_context(_ab_callcenter_workflow=_CC_WORKFLOW).create(line_values)
        self._pos_apply_payload_promotion(header._branch_records(), payload)

    @api.model
    def _pos_submit_to_branch_rpc(self, payload):
        if payload.get('submission_guard_version') != 2:
            raise UserError(_('Reload the POS to use protected branch submission.'))
        payload = {k: deepcopy(v) for k, v in payload.items() if not k.startswith('_branch_')}
        token = str((payload.get('header') or {}).get('pos_client_token') or uuid4()).strip()
        values = self._pos_editable_header_vals(payload.get('header') or {})
        values['pos_client_token'] = token
        payload['header'] = values
        payload['lines'] = [self._pos_editable_line_vals(line) for line in payload.get('lines') or []]
        existing = self.env['ab_sales_header'].search(fields.Domain('pos_client_token', '=', token), limit=1)
        if not existing or not existing.branch_submission_started:
            self._validate_submission_promotion(payload)
        header, duplicate, _policy = self._pos_create_prepending_header_from_payload(payload)
        if header.store_id.id != int(values.get('store_id') or 0):
            raise AccessError(_('This store is not allowed.'))
        if header.status in ('pending', 'saved'):
            header.check_access('read')
            return header._branch_result()
        with header._branch_attempt():
            if header.sudo().branch_replacement_token:
                raise UserError(_('This rejected attempt was restored as a draft. Refresh the POS to continue.'))
            if header.status in ('pending', 'saved'):
                return header._branch_result()
            stored = header.sudo().branch_submission_payload or {}
            client = self.env['ab_sales_branch_client']
            config = client._config(header.store_id)
            target = config._native_destination()
            if stored and stored.get('_branch_contract_version') != 2:
                raise UserError(_('This historical request requires manual reconciliation on the branch.'))
            if stored:
                config._check_native_destination(stored)
                observed = config._native_document_status(token)
                if observed.get('request_revision') == header.branch_request_revision:
                    header._apply_branch_response(observed, config)
                    if header.status in ('pending', 'saved') or (header.status == 'rejected' and not payload.get('correction')):
                        return header._branch_result()
            config._require_native_write()
            first_attempt = not stored
            if stored and payload.get('correction'):
                stored = self._prepare_bill_correction(header, payload)
            elif header._correction_marker():
                raise UserError(_('Cancel the correction before retrying the original bill.'))
            if stored:
                # Every retry replays the original request, including rejected bills.
                # Never rebuild identifiers/prices or advance its revision from UI data.
                payload = deepcopy(stored)
                wire = payload['_branch_wire_payload']
            else:
                # Audit metadata is server-derived only for a newly frozen attempt.
                values.update(self._pos_submission_header_vals(payload))
                wire = client._sale_payload(payload)
                if duplicate:
                    with self.env.cr.savepoint():
                        self._replace_branch_bill(header, payload)
                payload = dict(payload, _branch_wire_payload=wire, _branch_contract_version=2, **target)
                header.sudo()._write_branch_state({'branch_submission_payload': payload,
                    'branch_submission_started': True})
            log = self.env['ab_sales_callcenter_rpc_log'].sudo().create({'rpc_config_id': config.id,
                'store_id': header.store_id.id, 'payload_token': token, 'request_revision': header.branch_request_revision,
                'push_to_eplus_requested': False, 'state': 'started', 'submitted_by_id': self.env.uid,
                'submitted_at': fields.Datetime.now()})
            header.sudo()._write_branch_state({'status': 'unknown', 'push_state': 'none', 'push_message': '',
                                                'branch_rejection_editable': False})
            self.env.cr.commit()
            header._lock_branch_bill()
            try:
                response = config._native_call('submit_stock_sale', token=token, payload=wire,
                                               request_revision=header.branch_request_revision)
                header._apply_branch_response(response, config)
            except BranchBeforeDispatch as error:
                if first_attempt:
                    header.sudo()._write_branch_state({'status': 'prepending', 'push_state': 'error',
                        'push_message': str(error), 'branch_submission_started': False,
                        'branch_submission_payload': False})
                else:
                    header.sudo()._write_branch_state({'push_state': 'error', 'push_message': str(error)})
            except Exception as error:
                self.env.cr.rollback()
                header.invalidate_recordset()
                header.sudo()._write_branch_state({'status': 'unknown', 'push_state': 'error', 'push_message': str(error)})
            result = header._branch_result()
            log.write({'state': 'success' if result['status'] in ('pending', 'saved') else 'error',
                'remote_header_id': result['branch_header_id'], 'remote_status': result['status'],
                'remote_eplus_serial': 0, 'response_message': result['message'],
                'error_message': result['message'] if result['status'] in ('unknown', 'rejected') else ''})
            self.env.cr.commit()
            return result

    @api.model
    def pos_submission_states(self, tokens=None, pos_hr_session_token=None):
        if not isinstance(tokens, list) or len(tokens) > 200 or any(not isinstance(t, str) for t in tokens):
            raise UserError(_('Provide at most 200 request tokens.'))
        self._pos_require_sales_session(pos_hr_session_token)
        headers = self.env['ab_sales_header'].search(fields.Domain('pos_client_token', 'in', tokens))
        employee = self._pos_draft_employee(pos_hr_session_token=pos_hr_session_token)
        if employee and 'pos_hr_employee_id' in headers._fields:
            headers = headers.filtered(lambda header: header.pos_hr_employee_id == employee)
        headers._refresh_local_bill_statuses()
        return [dict(header._branch_result(), submission_in_progress=header._branch_submission_in_progress())
                for header in headers]


class BillDepartmentAccess(models.Model):
    _inherit = 'ab_hr_department'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env.registry.clear_cache()
        return records

    def write(self, vals):
        result = super().write(vals)
        if {'user_id', 'store_id', 'active'}.intersection(vals):
            self.env.registry.clear_cache()
        return result

    def unlink(self):
        result = super().unlink()
        self.env.registry.clear_cache()
        return result


class BillEmployeeAccess(models.Model):
    _inherit = 'ab_hr_employee'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env.registry.clear_cache()
        return records

    def write(self, vals):
        result = super().write(vals)
        if {'user_id', 'department_id', 'active'}.intersection(vals):
            self.env.registry.clear_cache()
        return result

    def unlink(self):
        result = super().unlink()
        self.env.registry.clear_cache()
        return result


class BillReplicaAccess(models.Model):
    _inherit = 'ab_replica_db'

    def write(self, vals):
        result = super().write(vals)
        if 'allowed_sales_store_ids' in vals:
            self.env.registry.clear_cache()
        return result


class LocalReturns(models.Model):
    _inherit = 'ab_sales_return_header'

    active = fields.Boolean(default=True)

    def _abandon_unsubmitted_return(self):
        self.ensure_one()
        self.lock_for_update()
        self.invalidate_recordset()
        if (not self.is_callcenter_order or self.status != 'prepending'
                or self.sudo().branch_submission_payload or self.branch_return_id
                or self.branch_cashier_entry_id or self.sales_return_id or self.f_transaction_id):
            return False
        return super().unlink()

    def unlink(self):
        raise UserError(_('Archive callcenter bills instead of deleting them.'))
