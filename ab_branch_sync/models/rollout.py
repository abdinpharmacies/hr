"""Report a frozen cutoff and acknowledge only a committed full stock snapshot."""
from decimal import Decimal
import json
import logging

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, ValidationError

from .operation import digest


_logger = logging.getLogger(__name__)


class Rollout(models.Model):
    _inherit = 'ab_branch_sync_operation'

    @api.model
    def _rollout_states(self):
        return json.loads(self._param('rollouts', '{}'))

    @api.model
    def _rollout_report(self, store, origin):
        domain = [('store_id', '=', store.id)]
        journal = self.sudo().with_context(active_test=False)
        outgoing = domain + [('direction', '=', 'out')]
        if journal.search_count(outgoing + [('origin', '!=', origin)], limit=1):
            raise ValidationError(_('The branch journal contains another database origin.'))
        pending = journal.search(outgoing + [('state', '!=', 'accepted')], order='serial')
        cache = self.env['ab_sales_inventory'].sudo()
        history = sum(self.env[model].sudo().with_context(active_test=False).search_count(domain + criteria)
                      for model, criteria in (
                          ('ab_sales_stock_allocation', []), ('ab_sales_native_payment', []),
                          ('ab_sales_header', ['|', ('native_submitted','=',True), ('native_posted','=',True)]),
                          ('ab_sales_return_header', [('native_posted','=',True)])))
        return {'serial': journal.search(outgoing, order='serial desc', limit=1).serial or 0, 'history': history, 'unresolved': len(pending),
                'journal': digest([(o.serial,o.kind,o.source_document,o.payload_hash,o.state) for o in pending]),
                'review_operations': [f'{o.serial} {o.kind} {o.source_document} ({o.state})' for o in pending],
                'revision': cache.search(domain, order='central_revision desc', limit=1).central_revision or 0,
                'watermark': cache.search(domain, order='central_watermark desc', limit=1).central_watermark or 0}

    @api.model
    def _fresh_store_issue(self, store, *, allow_snapshot=False):
        domain = [('store_id', '=', store.id)]
        if not allow_snapshot and self.env['ab_sales_inventory'].sudo().with_context(active_test=False).search_count(domain, limit=1):
            return _('Store %s already has a stock cache.', store.code)
        checks = [
            ('ab_branch_sync_operation', [('direction', '=', 'out')]),
            ('ab_sales_stock_allocation', []), ('ab_sales_native_payment', []),
            ('ab_sales_header', ['|', '|', ('native_submitted', '=', True), ('native_posted', '=', True),
                                 ('status', 'in', ['pending', 'saved', 'unknown'])]),
            ('ab_sales_return_header', ['|', ('native_posted', '=', True),
                                        ('status', 'in', ['pending', 'saved', 'unknown'])]),
        ]
        for model, criteria in checks:
            if self.env[model].sudo().with_context(active_test=False).search_count(domain + criteria, limit=1):
                return _('Store %(store)s has existing activity in %(model)s.', store=store.code, model=model)
        return False

    @api.model
    def _poll_rollouts(self, fresh_connection=None, selected_store=None):
        if not all(self._param(key) for key in ('url','database','api_key')):
            return
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        body = {'origin':origin}
        info = fresh_connection or self._request('rollout', body)
        local = self.env['ab_replica_db'].get_current_from_config()._sync_stores()
        states = info['rollouts']
        if not states:
            return
        missing = states.keys() - set(local.mapped('code'))
        if missing and selected_store is None:
            info = self._request('rollout', dict(body, rollout_errors={
                code: _('Replicate the branch identity and store assignments before connecting.')
                for code in missing}))
            states = info['rollouts']
        candidates = local & selected_store if selected_store is not None else local
        for store in candidates.filtered(lambda s: s.code in states and states[s.code]['state'] != 'ready'):
            try:
                with self.env.cr.savepoint():
                    proof = json.loads(self._param('rollout_proof.' + str(store.id), '{}'))
                    state = states[store.code]
                    if state.get('fresh_seed'):
                        store.lock_for_update(allow_referencing=True)
                        has_snapshot = bool(state['ticket'] and proof.get('ticket') == state['ticket'])
                        issue = self._fresh_store_issue(store, allow_snapshot=has_snapshot)
                        if issue:
                            raise ValidationError(issue)
                        if has_snapshot:
                            # An RPC or cron can poll twice in the same transaction.
                            if store.id in self.env.cr.postcommit.data.get('ab_branch_sync.opening_proofs', set()):
                                continue
                            info = self._request('rollout', dict(body, fresh_proofs={store.code: proof}))
                        elif state['state'] == 'waiting':
                            info = self._request('rollout', dict(body, start_fresh=[store.code]))
                            if info['rollouts'][store.code]['state'] == 'waiting':
                                raise ValidationError(info['rollouts'][store.code]['issue'] or _('Awaiting verified branch opening stock.'))
                    elif fresh_connection or (
                            'fresh_seed' in state and state['state'] == 'waiting'
                            and not self._fresh_store_issue(store)):
                        # Leave a pristine branch eligible even if its cron runs before the seed finishes.
                        continue
                    else:
                        entry = {'report': self._rollout_report(store, origin), 'proof': proof}
                        info = self._request('rollout', dict(body, rollout_reports={store.code: entry}))
                    states = info['rollouts']
                    if states[store.code]['state'] == 'snapshot':
                        connection = self._request('connection', body)
                        self._save_connection(connection)
                        self._refresh_snapshots(store_ids=store.ids)
                        states[store.code] = dict(states[store.code], issue=False)
            except (ValidationError, AccessError, ConcurrencyError, LockError, requests.RequestException) as exc:
                # Persist an actionable error against this store where transport is available.
                _logger.warning('Inventory rollout pending for store %s (%s)', store.code, type(exc).__name__)
                message = str(exc) if isinstance(exc, (AccessError, ValidationError)) else _('Central connection failed.')
                self._request('rollout', dict(body, rollout_errors={store.code:message[:1000]}))
                if fresh_connection:
                    raise
        # Also recover a lost acknowledgment reply. Only central can mark a row ready.
        if (any(s['state'] == 'ready' for s in states.values())
                and (states != self._rollout_states() or not self._param('ready'))):
            connection = self._request('connection', body)
            self._save_connection(connection)
            # Each acknowledged store already committed its full snapshot. A sibling
            # waiting for repair must not roll back this store's enrollment.
            if all(states.get(code, {}).get('state') == 'ready' for code in connection['stores']):
                params = self.env['ir.config_parameter'].sudo()
                for code in connection['stores']:
                    store = local.filtered(lambda item: item.code == code)
                    self._check_enrolled_store(store)
                params.set_param('ab_central_branch_connection.ready', True)
                params.set_param('ab_central_branch_connection.connection_status', 'connected')
        return states

    @api.model
    def _cron_retry(self):
        try:
            with self.env.cr.savepoint():
                # New stores bind when selected in POS. Resume only a snapshot handshake
                # that was already in progress on this installation.
                if any(row.get('ticket') and row['state'] != 'ready' for row in self._rollout_states().values()):
                    self._poll_rollouts()
        except (requests.RequestException, ValidationError, AccessError, ConcurrencyError, LockError) as exc:
            # A failed rollout leaves existing enrolled stores available.
            _logger.warning('Inventory rollout check-in failed (%s)', type(exc).__name__)
        return super()._cron_retry()

    @api.model
    def _rollout_proof(self, store, pages, ticket):
        cache = self.env['ab_sales_inventory'].sudo().with_context(active_test=False)
        rows = cache.search([('store_id','=',store.id)])
        actual = []
        items = {item['code']: item for page in pages for item in page['products']}
        for row in rows:
            code = row.product_code
            item = items.pop(code, {})
            if item and item.get('selling_units') != row.product_id._rollout_unit_signature():
                raise ValidationError(_('Selling units differ for product %s.', code))
            expected = dict(item.get('opening_physical', {}))
            for batch in row.central_batches or []:
                quantity = (Decimal(str(batch['qty'])) * Decimal(str(batch['physical_per_box']))
                            / Decimal(str(batch['box_factor'])))
                source = batch['source_id']
                physical = int(quantity.to_integral_value())
                # Reference quantities travel with eight decimal places.
                restored = (Decimal(physical) * Decimal(str(batch['box_factor']))
                            / Decimal(str(batch['physical_per_box']))).quantize(Decimal('.00000001'))
                if physical != expected.pop(str(source), None) or restored != Decimal(str(batch['qty'])):
                    raise ValidationError(_('Opening quantity differs for product %(code)s, batch %(batch)s.',
                                            code=code, batch=source))
                actual.append((code, source, physical))
            if expected:
                raise ValidationError(_('Missing opening batches for product %(code)s: %(batches)s',
                                        code=code, batches=list(expected)))
        if items:
            raise ValidationError(_('Opening products missing from the branch cache: %s', list(items)))
        proof = json.dumps({'ticket': ticket, 'digest': digest(sorted(actual))})
        self.env['ir.config_parameter'].sudo().set_param(
            'ab_central_branch_connection.rollout_proof.' + str(store.id), proof)
        self.env.cr.postcommit.data.setdefault('ab_branch_sync.opening_proofs', set()).add(store.id)
