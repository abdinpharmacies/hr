import math
from uuid import UUID

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.ab_central_sync.models.gateway import fingerprint
from .received_documents import _RECEIVING


class SalesReplica(models.Model):
    _inherit = 'ab_replica_db'

    receive_branch_sales = fields.Boolean(string='Receive branch sales', groups='base.group_system', copy=False)


class SalesReader(models.Model):
    _inherit = 'res.users'

    def write(self, vals):
        result = super().write(vals)
        if 'inventory_store_ids' in vals:
            # Evaluated record-rule domains include this user's assigned store IDs.
            self.env.registry.clear_cache()
        return result


class SalesReceiver(models.Model):
    _inherit = 'ab_central_sync_request'

    @api.model
    def _execute(self, binding, action, body):
        if action == 'connection':
            result = super()._execute(binding, action, body)
            if binding.replica_id.receive_branch_sales:
                result['sales_actions'].append('sales_receipt')
            return result
        if action != 'sales_receipt':
            return super()._execute(binding, action, body)
        if (not isinstance(body, dict) or body.get('origin') != binding.origin
                or not binding.replica_id.receive_branch_sales):
            raise AccessError(_('Branch sales receipt is disabled or unauthorized.'))
        with self.env.cr.savepoint():
            return self._branch_sales_receipt(binding, binding._stores(), body)

    def _branch_sales_receipt(self, binding, stores, body):
        event = body.get('event')
        store = stores.filtered(lambda s: s.code == event.get('store')) if isinstance(event, dict) else stores.browse()
        if len(store) != 1:
            raise AccessError(_('Branch API access is unavailable.'))
        kind = event.get('kind')
        if (event.get('origin') != binding.origin or event.get('version') != 1
                or kind not in ('sale', 'payment', 'cancel', 'return', 'refund')
                or type(event.get('document')) is not int or not 0 < event['document'] < 2**31
                or not isinstance(event.get('lines'), list) or len(event['lines']) > 2000
                or type(event.get('amount')) not in (float, int) or not math.isfinite(event['amount'])):
            raise ValidationError(_('Invalid requested fields.'))
        if kind in ('sale', 'return'):
            if not event['lines'] or any(not isinstance(row, dict) or type(row.get('line')) is not int or not 0 < row['line'] < 2**31
                    or not isinstance(row.get('product'), str) or not row['product']
                    or not isinstance(row.get('unit'), str) or not row['unit']
                    or any(type(row.get(k)) not in (float, int) or not math.isfinite(row[k]) or row[k] <= 0
                           for k in ('qty', 'factor')) for row in event['lines']):
                raise ValidationError(_('Invalid requested fields.'))
            if len({row['line'] for row in event['lines']}) != len(event['lines']):
                raise ValidationError(_('Duplicate branch line number.'))
            if kind == 'sale' and any(type(r.get('price')) not in (int, float) or
                    not math.isfinite(r['price']) or r['price'] < 0 for r in event['lines']):
                raise ValidationError(_('Invalid branch sale price.'))
        elif event['lines']:
            raise ValidationError(_('Invalid requested fields.'))
        token = str(UUID(event['token']))
        key = f"{event['store']}:{kind}:{event['document']}"
        domain = fields.Domain('binding_id', '=', binding.id)
        previous = self.search(domain & fields.Domain('request_id', '=', token), limit=1)
        digest = fingerprint(event)
        if previous:
            if previous.model_name != 'branch_sales_report' or previous.payload_hash != digest:
                raise ValidationError(_('Invalid target reference.'))
            if previous.record_id:
                return {'token': token, 'reference': previous.id, 'state': 'received'}
        else:
            if self.search_count(domain & fields.Domain('model_name', '=', 'branch_sales_report')
                                 & fields.Domain('source_reference', '=', key), limit=1):
                raise ValidationError(_('Invalid target reference.'))
            previous = self.create({'binding_id': binding.id, 'request_id': token,
                'source_reference': key, 'model_name': 'branch_sales_report',
                'payload_hash': digest, 'snapshot': event, 'state': 'completed'})
        parent = None
        if kind != 'sale':
            required = {'payment': 'sale', 'cancel': 'sale', 'return': 'sale', 'refund': 'return'}[kind]
            receipt = self.search(domain & fields.Domain('request_id', '=', str(UUID(event['parent'])))
                                  & fields.Domain('model_name', '=', 'branch_sales_report'), limit=1)
            if not receipt or receipt.snapshot['store'] != event['store'] or receipt.snapshot['kind'] != required:
                raise ValidationError(_('Invalid target reference.'))
            model = 'ab_sales_return_header' if required == 'return' else 'ab_sales_header'
            parent = self.env[model].search([('receipt_id', '=', receipt.id), ('store_id', '=', store.id)], limit=1)
            if not parent:
                raise ValidationError(_('Receive the original branch document first.'))
            if kind != 'return' and parent.source_document != event['document']:
                raise ValidationError(_('Invalid target reference.'))

        if kind in ('sale', 'return'):
            model = 'ab_sales_header' if kind == 'sale' else 'ab_sales_return_header'
            values = dict(receipt_id=previous.id, replica_id=binding.replica_id.id, store_id=store.id,
                          source_document=event['document'], amount=event['amount'],
                          occurred_at=fields.Datetime.to_datetime(event.get('occurred_at')), line_ids=[])
            if parent:
                values['sale_id'] = parent.id
                originals = {line.source_line: line for line in parent.line_ids}
            for row in event['lines']:
                vals = dict(source_line=row['line'], product_code=row['product'], qty=row['qty'],
                            unit=row['unit'], factor=row['factor'])
                if kind == 'sale':
                    vals['sell_price'] = row['price']
                else:
                    original = originals.get(row.get('original_line'))
                    if not original or original.product_code != row['product']:
                        raise ValidationError(_('Invalid original branch sale line.'))
                    vals['sale_line_id'] = original.id
                values['line_ids'].append(fields.Command.create(vals))
            document = self.env[model].with_context(_sales_receiver=_RECEIVING).create(values)
        else:
            document = parent
            document.lock_for_update()
            if document.status != 'pending':
                raise ValidationError(_('The branch document already has a final status.'))
            document.with_context(_sales_receiver=_RECEIVING).write({
                'status': 'cancelled' if kind == 'cancel' else 'saved'})
        previous.write({'record_id': document.id})
        return {'token': token, 'reference': previous.id, 'state': 'received'}


class ReceiverPolicy(models.Model):
    _inherit = 'ab_central_sync_policy'

    def _is_api_model(self, name):
        return name not in {'ab_sales_header', 'ab_sales_line', 'ab_sales_return_header',
                            'ab_sales_return_line'} and super()._is_api_model(name)
