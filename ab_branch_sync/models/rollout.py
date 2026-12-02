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
    def _poll_rollouts(self):
        if not all(self._param(key) for key in ('url','database','api_key')):
            return
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        body = {'origin':origin}
        info = self._request('rollout', body)
        local = self.env['ab_replica_db'].get_current_from_config()._sync_stores()
        states = info['rollouts']
        if not states:
            return
        missing = states.keys() - set(local.mapped('code'))
        if missing:
            self._request('rollout', dict(body, rollout_errors={
                code: _('Replicate the branch identity and store assignments before connecting.')
                for code in missing}))
        for store in local.filtered(lambda s: s.code in states and states[s.code]['state'] != 'ready'):
            try:
                with self.env.cr.savepoint():
                    proof = json.loads(self._param('rollout_proof.' + str(store.id), '{}'))
                    entry = {'report': self._rollout_report(store, origin), 'proof': proof}
                    info = self._request('rollout', dict(body, rollout_reports={store.code: entry}))
                    states = info['rollouts']
                    if states[store.code]['state'] == 'snapshot':
                        connection = self._request('connection', body)
                        self._save_connection(connection)
                        self._refresh_snapshots(store_ids=store.ids)
            except (ValidationError, AccessError, ConcurrencyError, LockError, requests.RequestException) as exc:
                # Persist an actionable error against this store where transport is available.
                _logger.warning('Inventory rollout pending for store %s (%s)', store.code, type(exc).__name__)
                message = str(exc) if isinstance(exc, (AccessError, ValidationError)) else _('Central connection failed.')
                self._request('rollout', dict(body, rollout_errors={store.code:message[:1000]}))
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

    @api.model
    def _cron_retry(self):
        try:
            with self.env.cr.savepoint():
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
