"""Online confirmations for submitted purchases and reported branch sale shortages."""
from decimal import Decimal
from uuid import UUID, uuid4, uuid5

from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .gateway import fingerprint


ONLINE_ACTIONS = frozenset(('pending_purchase_receipt', 'approve_purchase_receipt',
                            'pending_shortage', 'confirm_shortage', 'shortage_confirmation'))


def page(records, domain, body):
    cursor, direction = body.get('cursor', 0), body.get('direction', 'next')
    if type(cursor) is not int or cursor < 0 or direction not in ('previous', 'next', 'refresh'):
        raise ValidationError(_('Invalid page cursor.'))
    count = records.search_count(domain)
    if not count or body.get('count_only') is True:
        return count, records.browse()
    previous = direction == 'previous'
    tail = [('id', '<' if previous else '>=' if direction == 'refresh' else '>', cursor)]
    return count, (records.search(domain + tail, limit=1, order='id desc' if previous else 'id') or
                   records.search(domain, order='id desc' if previous else 'id', limit=1))


class Inventory(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[('ab_central_sync_request', 'Branch stock confirmation')],
                                 ondelete={'ab_central_sync_request': 'set default'})


class Store(models.Model):
    _inherit = 'ab_store'

    # A shared row version makes concurrent issues of the same batch retry on
    # PostgreSQL repeatable read, even when they belong to different sale lines.
    online_stock_revision = fields.Integer(readonly=True, copy=False, groups='base.group_system')


class OnlineStock(models.Model):
    _inherit = 'ab_central_sync_request'

    def _online_stock_action(self, binding, action, body):
        store = binding._stores().filtered(lambda s: s.code == body.get('store'))
        if (len(store) != 1 or binding.origin != body.get('origin')
                or binding.replica_id.central_purchase_user_id != binding.user_id):
            raise AccessError(_('Branch API access is unavailable.'))
        if 'ab_central_sync_operation' in self.env:
            # Transactional installations retain their original v3 controller.
            raise AccessError(_('Use the approved inventory workflow.'))
        if action in ('pending_purchase_receipt', 'approve_purchase_receipt'):
            if 'ab_purchase_header' not in self.env:
                raise ValidationError(_('Purchase receipts are unavailable.'))
            result = self._online_purchase(binding, store, action, body)
        else:
            result = self._online_shortage(binding, store, action, body)
        return dict(result, store=store.code)

    def _confirmation(self, binding, token, source, kind, content, record_id):
        return self.create({'binding_id': binding.id, 'request_id': token, 'source_reference': source,
                            'model_name': kind, 'payload_hash': fingerprint(content), 'snapshot': content,
                            'record_id': record_id, 'state': 'completed'})

    def _purchase_details(self, doc):
        return {'key': str(doc.id), 'invoice': doc.doc_code, 'store': doc.store_id.code,
                'supplier': doc.supplier_id.display_name, 'lines': [
                    dict(line_ref=line.id, batch=line.source_id.id, expiry=fields.Date.to_string(line.exp_date) or False,
                         product=line.product_id.display_name, unit=line.uom_id.display_name,
                         factor=line.basis_unit_factor, qty=line.qty, bonus=line.bonus)
                    for line in doc.line_ids.sorted('id')]}

    def _receipt_moves(self, doc):
        if not doc.line_ids:
            return self.env['ab_inventory']
        return self.env['ab_inventory'].search([('model_ref', '=', 'ab_purchase_line'),
                                                ('res_id', 'in', doc.line_ids.ids)])

    def _online_purchase(self, binding, store, action, body):
        docs = self.env['ab_purchase_header'].with_context(lang='en_US')
        domain = [('store_id', '=', store.id), ('status', '=', 'pending'), ('branch_receipt_key', '=', False)]
        if action == 'pending_purchase_receipt':
            # Warehouse dispatch is separate from physical receipt. Only list
            # purchases whose movements have been released to this store.
            released = self.env['ab_inventory'].search([
                ('model_ref', '=', 'ab_purchase_line'), ('store_id', '=', store.id), ('status', '=', 'pending_store')])
            released_lines = released.mapped('res_id')
            domain.extend([('line_ids', 'in', released_lines),
                           ('line_ids', 'not any', [('id', 'not in', released_lines)])])
            count, doc = page(docs, domain, body)
            item = self._purchase_details(doc) if doc else None
            return dict(pending_count=count, receipt=dict(item, revision=fingerprint(item), cursor=doc.id) if doc else False,
                        previous=bool(doc and docs.search_count(domain + [('id', '<', doc.id)], limit=1)),
                        next=bool(doc and docs.search_count(domain + [('id', '>', doc.id)], limit=1)))
        key = body['receipt_key']
        actor, employee = body.get('actor'), body.get('employee')
        if not all(isinstance(v, str) and 0 < len(v.strip()) <= 256 for v in (actor, employee)):
            raise ValidationError(_('Invalid purchase receipt.'))
        doc = docs.search([('id', '=', int(key)), ('store_id', '=', store.id), ('branch_receipt_key', '=', False)], limit=1)
        result = dict(key=key, state='unavailable')
        if not doc:
            return result
        store.lock_for_update()
        doc._lock_submission_rows(doc)
        previous = self.search([('binding_id', '=', binding.id), ('model_name', '=', 'online_purchase_receipt'),
                                ('source_reference', '=', str(doc.id))], limit=1)
        if previous and doc.status == 'saved':
            return dict(result, state='already_received')
        if doc.status != 'pending' or not doc.line_ids:
            return result
        doc.line_ids.lock_for_update()
        if not doc.je_header_id.is_posted or fingerprint(self._purchase_details(doc)) != body.get('revision'):
            return dict(result, state='changed')
        moves = self._receipt_moves(doc)
        moves.lock_for_update()
        by_line = {m.res_id: m for m in moves}
        if len(moves) != len(doc.line_ids) or set(by_line) != set(doc.line_ids.ids):
            return dict(result, state='changed')
        for line in doc.line_ids:
            move = by_line[line.id]
            if (move.store_id != store or move.source_id != line.source_id or not line.source_id
                    or move.status != 'pending_store' or line.qty < 0 or line.bonus < 0
                    or move.qty != line.source_id._to_physical(line.qty + line.bonus)):
                return dict(result, state='changed')
        # Promote exactly the movements already created on purchase submission.
        # Never create a second receipt or repost the supplier journal entry.
        for move in moves:
            move.btn_saved_store()
        doc.write({'status': 'saved'})
        self._confirmation(binding, str(uuid4()), str(doc.id), 'online_purchase_receipt',
                           dict(body, movements=moves.ids, api_user=binding.user_id.id), doc.id)
        return dict(result, state='received')

    def _online_shortage(self, binding, store, action, body):
        # Branch owns the bill. Only an immutable line reference, product/unit
        # and the original verified shortage are needed to issue inventory.
        key = str(UUID(body['line_key']))
        central = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        if body.get('central') != central:
            raise AccessError(_('Invalid target reference.'))
        code, unit, factor, limit = (body[k] for k in ('product', 'unit', 'factor', 'limit'))
        if any(type(x) not in (int, float) or not 0 < x < float('inf') for x in (factor, limit)):
            raise ValidationError(_('Invalid requested fields.'))
        identity = {k: body[k] for k in ('line_key', 'store', 'product', 'unit', 'factor', 'limit', 'origin', 'central')}
        history = self.search([('binding_id', '=', binding.id), ('model_name', '=', 'local_shortage_issue'),
                               ('source_reference', '=like', key + ':%')], order='id')
        if history and any(history[0].snapshot[k] != v for k, v in identity.items()):
            raise AccessError(_('Request content mismatch.'))
        seq = len(history)
        token = str(uuid5(UUID(key), str(seq)))
        issued = sum(Decimal(str(r.snapshot['quantity'])) for r in history)
        if action != 'pending_shortage':
            submitted = str(UUID(body['request_id']))
            prior = history.filtered(lambda r: r.request_id == submitted)
            if action == 'shortage_confirmation':
                return dict(request_id=submitted, state='issued' if prior else 'unknown',
                            receipt=prior.snapshot if prior else False)
            content = dict(identity, **{k: body[k] for k in ('revision', 'source_id', 'quantity', 'note', 'actor')})
            if prior:
                if prior.payload_hash != fingerprint(content):
                    raise AccessError(_('Request content mismatch.'))
                return dict(request_id=submitted, state='issued', receipt=prior.snapshot)
            if submitted != token:
                return dict(request_id=submitted, state='changed')
            store.lock_for_update()
        product = self.env['ab_product'].with_context(lang='en_US').search([('code', '=', code)], limit=2)
        if len(product) != 1 or len(product.uom_ids.filtered(lambda u: u.name == unit and u.factor == factor)) != 1:
            raise ValidationError(_('Invalid target reference.'))
        data = self._branch_sales_stock(binding, store, {'codes': [code], 'store': store.code})
        batches = [dict(id=r['source_id'], name=str(r['source_id']), expiry=r['expiry'],
                        price=r['price'] * factor, available=r['qty'] / factor)
                   for r in data['stores'][store.code][code]['batches']]
        revision = fingerprint([identity, seq, batches])
        if action == 'pending_shortage':
            return dict(request_id=token, revision=revision, batches=batches, issued=float(issued))
        if body['revision'] != revision:
            return dict(request_id=token, state='changed')
        qty, sid = body['quantity'], body['source_id']
        batch = next((b for b in batches if b['id'] == sid), None)
        if (not batch or type(sid) is not int or type(qty) not in (float, int)
                or not 0 < qty <= batch['available'] or issued + Decimal(str(qty)) > Decimal(str(limit))
                or any(not isinstance(body[k], str) or not 0 < len(body[k].strip()) <= size
                       for k, size in [('note', 1000), ('actor', 256)])):
            return dict(request_id=token, state='refused')
        source = self.env['ab_product_source'].browse(sid)
        reference = Decimal(str(qty)) * Decimal(str(factor))
        pieces = source._to_physical(reference / Decimal(str(source.basis_unit_factor)))
        if pieces <= 0:
            return dict(request_id=token, state='refused')
        # Both token and line/sequence slot are unique within the binding.
        # Journal + movement + store version commit or roll back together.
        issue = self._confirmation(binding, token, f'{key}:{seq}', 'local_shortage_issue', content, sid)
        ref = 'branch-shortage/' + key
        h = self.env['ab_inventory_header'].create(dict(model_ref=self._name, res_id=issue.id,
                                                       header_ref=ref, store_id=store.id))
        self.env['ab_inventory'].create(dict(header_ref=ref, header_id=h.id, model_ref=self._name, res_id=issue.id,
                                             store_id=store.id, source_id=sid, qty=-pieces, status='saved'))
        store.online_stock_revision += 1
        return dict(request_id=token, state='issued', receipt=content)
