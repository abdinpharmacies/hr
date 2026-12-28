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
from .reporting_fields import ReportingValues, SALES_REPORTING_FIELDS, reporting_input
from .sales_metadata import merge_sync_evidence, sync_header_values, sync_metadata_input, with_sync_metadata


_PROTOCOL = 'branch-record-1'
_SYNC_PROTOCOL = 'branch-sync-2'
_STORE_ID_PROTOCOL = 'branch-sync-3'
_STORE_ID_OPERATIONS = frozenset({'sale.submit', 'return.submit', 'inventory.post'})
_DOCUMENTS = {'sale': 'ab_sales_header', 'return': 'ab_sales_return_header'}
_LINES = {'sale': 'ab_sales_line', 'return': 'ab_sales_return_line'}


def _id(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise _invalid()
    return value


class RecordSync(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _record_sync_scope(self, serial, origin, store_identifier):
        replica, stores = self._scope(serial, origin, write=True)
        if type(store_identifier) is int:
            store = (stores & stores.browse(_id(store_identifier))).sudo()
        elif isinstance(store_identifier, str):
            store = stores.filtered(lambda candidate: candidate.code == store_identifier).sudo()
        else:
            raise _invalid()
        if len(store) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        # Share the legacy receiver lock so the two protocols cannot create the
        # same document or stock rows concurrently during the transition.
        self._check_exclusive_stock_replica(store, replica)
        store._advance_sales_stock_revision()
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
        if not isinstance(document, dict):
            raise _invalid()
        protocol = document.get('schema')
        if protocol not in (_SYNC_PROTOCOL, _STORE_ID_PROTOCOL):
            if not isinstance(document.get('store'), str):
                raise _invalid()
            return self._sync_branch_sales_record(serial, origin, document)
        use_id = protocol == _STORE_ID_PROTOCOL
        store_key = 'store_id' if use_id else 'store'
        required = {'schema', 'operation', store_key, 'payload'}
        if (set(document) not in (required, required | {'optional'})
                or not isinstance(document['operation'], str)
                or not isinstance(document['payload'], dict)):
            raise _invalid()
        store = document[store_key]
        if use_id:
            _id(store)
            if document['operation'] not in _STORE_ID_OPERATIONS or 'store' in document['payload']:
                raise _invalid()
        elif not isinstance(store, str):
            raise _invalid()
        handler = self._branch_sync_handlers().get(document['operation'])
        if not handler:
            raise _invalid()
        optional = sync_metadata_input(document.get('optional', {}))
        # Workflow-specific authorization and operation identity stay with the handler.
        return handler(serial, origin, store, document['payload'], optional)

    @api.model
    def _branch_sync_handlers(self):
        return {
            'sale.submit': self._sync_sale_document,
            'return.submit': self._sync_return_document,
            'inventory.post': self._sync_inventory_movements,
        }

    @api.model
    def _branch_sync_optional_fields(self, model_name):
        """Add only fields that the owning workflow can safely leave unset."""
        return frozenset()

    @api.model
    def _sync_sale_document(self, serial, origin, store, payload, optional):
        return self._sync_document_kind(serial, origin, store, payload, optional, 'sale')

    @api.model
    def _sync_return_document(self, serial, origin, store, payload, optional):
        return self._sync_document_kind(serial, origin, store, payload, optional, 'return')

    @api.model
    def _sync_document_kind(self, serial, origin, store, payload, optional, kind):
        if (payload.get('store', store) != store or payload.get('kind', kind) != kind
                or payload.get('schema', _PROTOCOL) != _PROTOCOL):
            raise _invalid()
        document = dict(payload, store=store, kind=kind, schema=_PROTOCOL)
        return self._sync_branch_sales_record(serial, origin, with_sync_metadata(document, optional))

    @api.model
    def _sync_inventory_movements(self, serial, origin, store, payload, optional):
        if set(payload) != {'db_serial', 'rows'}:
            raise _invalid()
        return self.sync_branch_inventory(serial, origin, payload['db_serial'], store, payload['rows'],
                                          json_metadata=optional)

    @api.model
    def _sync_branch_sales_record(self, serial, origin, document):
        required = {
            'schema', 'db_serial', 'kind', 'res_id', 'store', 'posted_at', 'amount', 'original', 'is_delivery', 'lines',
        }
        if (set(document) - {'json_metadata', 'reporting'} != required or document['schema'] != _PROTOCOL
                or not isinstance(document['kind'], str) or document['kind'] not in _DOCUMENTS):
            raise _invalid()
        kind = document['kind']
        model_name = _DOCUMENTS[kind]
        header_allowed = SALES_REPORTING_FIELDS[model_name]
        line_allowed = SALES_REPORTING_FIELDS[_LINES[kind]]
        lines = document['lines']
        if (not isinstance(lines, list) or not 0 < len(lines) <= 250 or
                any(not isinstance(row, dict) for row in lines)):
            raise _invalid()
        header_reporting = reporting_input(document.get('reporting', {}), header_allowed)
        line_reporting = [reporting_input(row.get('reporting', {}), line_allowed) for row in lines]
        # Reporting snapshots are first-write-only. A rebuilt retry may have
        # different optional values, but must still match the original operation.
        document = {key: value for key, value in document.items() if key != 'reporting'}
        lines = [{key: value for key, value in row.items() if key != 'reporting'} for row in lines]
        document['lines'] = lines
        optional = sync_metadata_input(document.get('json_metadata', {}))
        if 'is_delivery' in optional:
            raise _invalid()
        number = _id(document['res_id'])
        if _id(document['db_serial']) != serial or type(document['is_delivery']) is not bool:
            raise _invalid()
        replica, store = self._record_sync_scope(serial, origin, document['store'])
        if type(document['store']) is int:
            # The authorized ID is the lookup key. Keep the stored receipt
            # shape so retries also match submissions made before the upgrade.
            document = dict(document, store=store.code)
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
        line_converter = ReportingValues(self.env[_LINES[kind]], store, line_reporting, line_allowed)
        commands = []
        for row, reporting in zip(lines, line_reporting):
            expected = {'res_id', 'product', 'unit', 'qty', 'factor', 'price', 'original'}
            if kind == 'sale':
                expected.add('net_amount')
            if (set(row) != expected
                    or not isinstance(row['unit'], str) or not 0 < len(row['unit']) <= 128):
                raise _invalid()
            line_id = _id(row['res_id'])
            if line_id in seen:
                raise _invalid()
            seen.add(line_id)
            self._validate_codes([row['product']])
            qty, factor = _number(row['qty'], True), _number(row['factor'], True)
            price = _number(row['price'])
            vals, unresolved = line_converter.values(reporting, product_code=row['product'])
            vals.update(product_code=row['product'], unit=row['unit'], qty=float(qty), factor=float(factor))
            if kind == 'return':
                sold = by_original.get(_id(row['original']))
                if not sold or sold.product_code != row['product']:
                    raise _invalid()
                returned[sold.id] += qty * factor
                if returned[sold.id] > _number(sold.qty) * _number(sold.factor, True) + Decimal('0.000001'):
                    raise _invalid()
                vals.update(source_line=line_id, sale_line_id=sold.id, sell_price=float(price))
            else:
                if row['original'] is not False:
                    raise _invalid()
                vals.update(res_id=line_id, sell_price=float(price))
                unresolved['net_amount'] = float(_number(row['net_amount']))
            if unresolved:
                vals['json_metadata'] = unresolved
            commands.append(fields.Command.create(vals))
        request = journal.create({
            'replica_id': replica.id, 'source_reference': key, 'payload_hash': fingerprint, 'snapshot': document,
            'request_id': str(uuid5(NAMESPACE_URL, f'ab-record-sync/{replica.db_serial}/{key}')),
        })
        metadata = sync_header_values(self.env[model_name], store, optional,
                                      allowed=self._branch_sync_optional_fields(model_name))
        converter = ReportingValues(self.env[model_name], store, [header_reporting], header_allowed)
        reporting_vals, unresolved = converter.values(header_reporting)
        if unresolved:
            metadata['json_metadata'] = {**(metadata['json_metadata'] or {}), **unresolved}
        metadata.update(reporting_vals)
        vals = dict(metadata, receipt_id=request.id, replica_id=replica.id, store_id=store.id,
                    amount=amount, occurred_at=posted, line_ids=commands)
        if kind == 'return':
            vals.update(source_document=number, sale_id=original.id)
        else:
            company = store.sales_company_id
            vals.update(res_id=number, is_delivery=document['is_delivery'],
                        company_id=company.id, currency_id=company.currency_id.id)
        self.env[model_name].sudo().with_context(_sales_receiver=_RECEIVING).create(vals)
        request.write({'result': result})
        return result

    @api.model
    def sync_branch_inventory(self, serial, origin, db_serial, store, rows, json_metadata=None):
        if _id(db_serial) != serial or not isinstance(rows, list) or not 0 < len(rows) <= 100:
            raise _invalid()
        replica, selected = self._record_sync_scope(serial, origin, store)
        optional = sync_metadata_input(json_metadata if json_metadata is not None else {})
        if '_batch_revisions' in optional:
            raise _invalid()
        incoming = {}
        wanted = defaultdict(set)
        for row in rows:
            required = {'res_id', 'model_ref', 'line', 'source', 'qty'}
            if (not isinstance(row, dict) or set(row) not in (required, required | {'batch_revision'})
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
            if 'batch_revision' in row:
                _id(row['batch_revision'])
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
        prior_moves = inventory.search([
            ('db_serial', '=', serial), ('store_id', '=', selected.id), ('status', '=', 'saved'),
            ('header_id', 'in', [header.id for header in headers.values()]),
        ])
        known_headers = {header.id: header for header in headers.values()}
        for move in prior_moves:
            header = known_headers[move.header_id]
            revisions = (header.json_metadata or {}).get('_batch_revisions', {})
            terms = move.source_id._stock_batch_revision(selected, revisions.get(str(move.res_id), 1))
            quantities[header] += abs(Decimal(str(move.qty))) * _number(terms['reference_per_piece'], True)
        vals = []
        touched = header_model.browse()
        updates = defaultdict(dict)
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
            version = row.get('batch_revision', 1)
            prior = (header.json_metadata or {}).get('_batch_revisions', {}).get(str(row['res_id']), 1)
            if existing and (existing.header_id != header.id or version != prior):
                raise _invalid()
            if not existing:
                touched |= header
                terms = source._stock_batch_revision(selected, version)
                if terms.get('batch_sales_factor'):
                    units = self.env['ab_product_uom'].sudo().with_context(lang='en_US', active_test=False).browse(
                        terms['sales_uom_id']).category_id.uom_ids
                    if not any(u.category_id.id == terms['category_id'] and u.name == line.unit
                               and _number(u.factor, True) == _number(line.factor, True) for u in units):
                        raise _invalid()
                quantities[header] += abs(row['qty']) * _number(terms['reference_per_piece'], True)
                if quantities[header] > _number(line.qty) * _number(line.factor, True) + Decimal('0.000001'):
                    raise _invalid()
                if version != 1:
                    updates[header][str(row['res_id'])] = version
            vals.append(dict(res_id=row['res_id'], model_ref=model, source_id=source.id,
                             store_id=selected.id, qty=row['qty'], header_id=header.id, header_ref=header.header_ref))
        for header, versions in updates.items():
            metadata = header.json_metadata or {}
            header.write({'json_metadata': dict(metadata, _batch_revisions={
                **metadata.get('_batch_revisions', {}), **versions,
            })})
        inventory._mirror_branch_movements(serial, vals)
        if optional:
            evidence = sync_header_values(self.env['ab_inventory_header'], selected, optional)
            for header in touched:
                merge_sync_evidence(header, evidence)
        return dict(state='received', db_serial=serial, res_ids=sorted(incoming))
