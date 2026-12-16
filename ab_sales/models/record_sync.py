"""Receive submitted documents separately from their append-only stock movements."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
import json
from uuid import NAMESPACE_URL, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_quantity

from .received_documents import _RECEIVING
from .receiver import _invalid, _number


_PROTOCOL = 'branch-record-1'
_DOCUMENTS = {'sale': 'ab_sales_header', 'return': 'ab_sales_return_header'}
_LINES = {'sale': 'ab_sales_line', 'return': 'ab_sales_return_line'}


def _id(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise _invalid()
    return value


class RecordSync(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _record_sync_scope(self, serial, origin, store_code):
        replica, stores = self._scope(serial, origin, write=True)
        store = stores.filtered(lambda candidate: candidate.code == store_code).sudo()
        if len(store) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        # Share the legacy receiver lock so the two protocols cannot create the
        # same document or stock rows concurrently during the transition.
        self._check_exclusive_stock_replica(store, replica)
        store.lock_for_update()
        store.sales_stock_revision += 1
        return replica, store

    @api.model
    def _record_sync_document(self, replica, store, kind, source_id):
        return self.env[_DOCUMENTS[kind]].sudo().search(
            fields.Domain('db_serial', '=', replica.db_serial)
            & fields.Domain('replica_id', '=', replica.id)
            & fields.Domain('store_id', '=', store.id)
            & fields.Domain('res_id', '=', source_id), limit=1,
        )

    @api.model
    def sync_branch_document(self, serial, origin, document):
        if (not isinstance(document, dict) or set(document) != {
                'schema', 'db_serial', 'kind', 'res_id', 'store', 'posted_at', 'amount', 'original', 'is_delivery', 'lines',
        } or document['schema'] != _PROTOCOL or not isinstance(document['kind'], str)
                or document['kind'] not in _DOCUMENTS):
            raise _invalid()
        number = _id(document['res_id'])
        if _id(document['db_serial']) != serial or type(document['is_delivery']) is not bool:
            raise _invalid()
        replica, store = self._record_sync_scope(serial, origin, document['store'])
        kind = document['kind']
        key = f'{store.code}:{kind}:{number}'
        journal = self.sudo().with_context(_sales_receiver=_RECEIVING)
        fingerprint = sha256(json.dumps(document, sort_keys=True, allow_nan=False).encode()).hexdigest()
        prior = journal.search([('replica_id', '=', replica.id), ('source_reference', '=', key)], limit=1)
        result = dict(state='received', db_serial=serial, res_id=number, kind=kind)
        if prior:
            if prior.payload_hash != fingerprint or prior.result != result:
                raise _invalid()
            return prior.result
        original = self.env['ab_sales_header']
        if kind == 'return':
            original = self._record_sync_document(replica, store, 'sale', _id(document['original']))
            if not original or original.status != 'saved':
                return dict(result, state='waiting_document')
        elif document['original'] is not False:
            raise _invalid()
        lines = document['lines']
        if not isinstance(lines, list) or not 0 < len(lines) <= 250:
            raise _invalid()
        amount = float(_number(document['amount']))
        posted = fields.Datetime.to_datetime(document['posted_at'])
        if not posted or posted > fields.Datetime.now() + timedelta(minutes=5):
            raise _invalid()
        seen = set()
        by_original = {line.res_id: line for line in original.line_ids} if original else {}
        previous = self.env['ab_sales_return_header'].sudo().search([('sale_id', '=', original.id)]) if original else self.env['ab_sales_return_header']
        returned = defaultdict(Decimal)
        for line in previous.line_ids:
            returned[line.sale_line_id.id] += _number(line.qty) * _number(line.factor, True)
        if original and round(amount + sum(previous.mapped('amount')), 4) > round(original.amount, 4):
            raise _invalid()
        commands = []
        for row in lines:
            expected = {'res_id', 'product', 'unit', 'qty', 'factor', 'price', 'original'}
            if kind == 'sale':
                expected.add('net_amount')
            if (not isinstance(row, dict) or set(row) != expected
                    or not isinstance(row['unit'], str) or not 0 < len(row['unit']) <= 128):
                raise _invalid()
            line_id = _id(row['res_id'])
            if line_id in seen:
                raise _invalid()
            seen.add(line_id)
            self._validate_codes([row['product']])
            qty, factor = _number(row['qty'], True), _number(row['factor'], True)
            price = _number(row['price'])
            vals = dict(product_code=row['product'], unit=row['unit'], qty=float(qty), factor=float(factor))
            if kind == 'return':
                sold = by_original.get(_id(row['original']))
                if not sold or sold.product_code != row['product']:
                    raise _invalid()
                returned[sold.id] += qty * factor
                if returned[sold.id] > _number(sold.qty) * _number(sold.factor, True) + Decimal('0.000001'):
                    raise _invalid()
                vals.update(source_line=line_id, sale_line_id=sold.id)
            else:
                if row['original'] is not False:
                    raise _invalid()
                vals.update(res_id=line_id, sell_price=float(price),
                            json_metadata={'net_amount': float(_number(row['net_amount']))})
            commands.append(fields.Command.create(vals))
        request = journal.create({
            'replica_id': replica.id, 'source_reference': key, 'payload_hash': fingerprint, 'snapshot': document,
            'request_id': str(uuid5(NAMESPACE_URL, f'ab-record-sync/{replica.db_serial}/{key}')),
        })
        vals = dict(receipt_id=request.id, replica_id=replica.id, store_id=store.id,
                    amount=amount, occurred_at=posted, line_ids=commands)
        if kind == 'return':
            vals.update(source_document=number, sale_id=original.id)
        else:
            vals.update(res_id=number, json_metadata={'is_delivery': document['is_delivery']})
        self.env[_DOCUMENTS[kind]].sudo().with_context(_sales_receiver=_RECEIVING).create(vals)
        request.write({'result': result})
        return result

    @api.model
    def sync_branch_inventory(self, serial, origin, db_serial, store, rows):
        if _id(db_serial) != serial or not isinstance(rows, list) or not 0 < len(rows) <= 100:
            raise _invalid()
        replica, selected = self._record_sync_scope(serial, origin, store)
        incoming = {}
        wanted = defaultdict(set)
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'res_id', 'model_ref', 'line', 'source', 'qty'}
                    or row['model_ref'] not in _LINES.values()):
                raise _invalid()
            try:
                qty = stock_piece_quantity(row['qty'])
            except ValueError:
                raise _invalid() from None
            if not qty:
                raise _invalid()
            move_id, line_id = _id(row['res_id']), _id(row['line'])
            _id(row['source'])
            if move_id in incoming or (row['qty'] < 0) != (row['model_ref'] == 'ab_sales_line'):
                raise _invalid()
            incoming[move_id] = dict(row, qty=qty)
            wanted[row['model_ref']].add(line_id)
        lines = {}
        for model, line_ids in wanted.items():
            available = self.env[model].sudo().search([
                ('db_serial', '=', serial), ('res_id', 'in', list(line_ids)), ('header_id.store_id', '=', selected.id),
                ('header_id.replica_id', '=', replica.id),
            ])
            if len(available) != len(line_ids):
                return dict(state='waiting_document', db_serial=serial, res_ids=[])
            for line in available:
                if line.header_id.receipt_id.snapshot.get('schema') != _PROTOCOL:
                    raise _invalid()
                lines[(model, line.res_id)] = line
        inventory = self.env['ab_inventory'].sudo()
        sources = self.env['ab_product_source'].sudo().browse({row['source'] for row in rows}).exists()
        source_map = {source.id: source for source in sources}
        released = {source.id for source, in inventory._read_group([
            ('store_id', '=', selected.id), ('source_id', 'in', sources.ids), ('qty', '>', 0), ('status', '=', 'saved'),
        ], ['source_id'])}
        header_model = self.env['ab_inventory_header'].sudo()
        headers = {}
        for model in wanted:
            local_ids = [lines[(model, line_id)].id for line_id in wanted[model]]
            for header in header_model.search([
                ('store_id', '=', selected.id), ('model_ref', '=', model), ('res_id', 'in', local_ids),
            ]):
                key = (model, header.res_id)
                if key in headers:
                    raise _invalid()
                headers[key] = header
        already = {move.res_id: move for move in inventory.search([
            ('db_serial', '=', serial), ('res_id', 'in', list(incoming)),
        ])}
        # Bound the mirrored quantity to the submitted line, independently of
        # whether a sale was delivered with zero or partial stock.
        quantities = defaultdict(Decimal)
        for header, source, qty in inventory._read_group([
            ('db_serial', '=', serial), ('store_id', '=', selected.id), ('status', '=', 'saved'),
            ('header_id', 'in', [header.id for header in headers.values()]),
        ], ['header_id', 'source_id'], ['qty:sum']):
            quantities[header] += abs(Decimal(str(qty))) * _number(source.basis_box_factor, True) / _number(source.basis_physical_per_box, True)
        vals = []
        for row in incoming.values():
            model = row['model_ref']
            line = lines[(model, row['line'])]
            source = source_map.get(row['source'])
            if not source or source.id not in released or source.product_id.code != line.product_code:
                raise _invalid()
            key = (model, line.id)
            header = headers.get(key)
            if not header:
                header = headers[key] = header_model.create(dict(
                    store_id=selected.id, model_ref=model, res_id=line.id,
                    header_ref=f'Branch {serial}: {model}/{line.res_id}',
                ))
            existing = already.get(row['res_id'])
            if existing and existing.header_id != header.id:
                raise _invalid()
            if not existing:
                quantities[header.id] += abs(row['qty']) * _number(source.basis_box_factor, True) / _number(source.basis_physical_per_box, True)
                if quantities[header.id] > _number(line.qty) * _number(line.factor, True) + Decimal('0.000001'):
                    raise _invalid()
            vals.append(dict(res_id=row['res_id'], model_ref=model, source_id=source.id,
                             store_id=selected.id, qty=row['qty'], header_id=header.id, header_ref=header.header_ref))
        inventory._mirror_branch_movements(serial, vals)
        return dict(state='received', db_serial=serial, res_ids=sorted(incoming))
