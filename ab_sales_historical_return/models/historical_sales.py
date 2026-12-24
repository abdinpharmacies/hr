from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import json
from uuid import NAMESPACE_URL, uuid5

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_sales.models.received_documents import _RECEIVING
from odoo.addons.ab_sales.models.receiver import _invalid, _number, _sales_origin


SCHEMA = 'branch-historical-sale-1'
REVIEW_SCHEMA = 'branch-historical-sale-review-1'
RETURN_RECEIPT_SCHEMA = 'branch-historical-return-1'
MONEY = Decimal('0.0001')


def needs_historical_review(sale):
    return (sale.receipt_id.snapshot.get('schema') == REVIEW_SCHEMA
            or (sale.json_message or {}).get('state') == 'needs_review')


def record_id(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise ValueError('Invalid Branch record ID')
    return value


def decimal_number(value, *, positive=False, step=None):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('Invalid quantity or amount') from None
    if not result.is_finite() or not 0 <= result <= 10**12 or (positive and not result):
        raise ValueError('Invalid quantity or amount')
    if step is not None and result != result.quantize(step, rounding=ROUND_HALF_UP):
        raise ValueError('Quantity or amount exceeds supported precision')
    return result


def text(value, limit):
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > limit:
        raise ValueError('Missing or invalid store, product, or unit')
    return value


def valid_lines(lines, *, review=False):
    if not isinstance(lines, list) or len(lines) > 250 or (not lines and not review):
        raise ValueError('Expected 1–250 original bill lines')
    result = {}
    scale = Decimal('0.00000001')
    for row in lines:
        if not isinstance(row, dict) or set(row) != {'id', 'product', 'unit', 'qty', 'factor', 'price', 'net'}:
            raise ValueError('Invalid original bill line')
        source_id = record_id(row['id'])
        if source_id in result:
            raise ValueError('Duplicate original bill line')
        result[source_id] = (
            text(row['product'], 64), text(row['unit'], 128),
            decimal_number(row['qty'], positive=True, step=scale),
            decimal_number(row['factor'], positive=True, step=scale),
            decimal_number(row['price'], step=scale),
            None if review and row['net'] is False else decimal_number(row['net'], step=MONEY),
        )
    return result


def review_evidence(review):
    if (not isinstance(review, dict) or set(review) != {'issues', 'source_totals', 'source_line_count', 'source_lines'}
            or not isinstance(review['issues'], list) or not 0 < len(review['issues']) <= 252
            or not isinstance(review['source_totals'], dict)
            or type(review['source_line_count']) is not int
            or not isinstance(review['source_lines'], list)
            or len(review['source_lines']) != min(review['source_line_count'], 250)):
        raise ValueError('Invalid historical review evidence')
    for issue in review['issues']:
        if not isinstance(issue, dict) or issue.keys() not in ({'message'}, {'message', 'line_id'}):
            raise ValueError('Invalid historical review issue')
        text(issue['message'], 256)
        if 'line_id' in issue:
            record_id(issue['line_id'])
    return dict(review, state='needs_review')


class HistoricalSalesImport(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _branch_sync_handlers(self):
        return {**super()._branch_sync_handlers(), 'historical_return.submit': self._receive_historical_return}

    @api.model
    def _historical_return_receipt(self, replica, store, number):
        receipt = self.sudo().search([
            ('replica_id', '=', replica.id), ('source_reference', '=', f'{store.code}:return:{number}'),
        ], limit=1)
        return receipt.filtered(lambda entry: entry.snapshot.get('schema') == RETURN_RECEIPT_SCHEMA)

    @api.model
    def _historical_line_reference(self, store, line):
        return f'{store.code}:historical-return-line:{line}'

    @api.model
    def _receive_historical_return(self, serial, origin, store, payload, optional):
        if optional or set(payload) != {'db_serial', 'res_id', 'original', 'amount', 'rows'}:
            raise _invalid()
        try:
            if record_id(payload['db_serial']) != serial:
                raise ValueError()
            return_id, original_id = record_id(payload['res_id']), record_id(payload['original'])
            amount = decimal_number(payload['amount'], step=MONEY)
            rows = payload['rows']
            if not isinstance(rows, list) or len(rows) > 250 or (amount == 0 and not rows):
                raise ValueError()
            proofs, movements = {}, set()
            for row in rows:
                if not isinstance(row, dict) or set(row) != {
                        'res_id', 'line', 'source', 'product', 'qty', 'reference_qty'}:
                    raise ValueError()
                line, move, source = (record_id(row[key]) for key in ('line', 'res_id', 'source'))
                pieces = stock_piece_quantity(row['qty'])
                if line in proofs or move in movements or pieces <= 0:
                    raise ValueError()
                proofs[line] = (dict(res_id=move, line=line, source=source, qty=stock_piece_payload(pieces),
                                     model_ref='ab_sales_return_line'),
                                text(row['product'], 128), decimal_number(row['reference_qty'], positive=True))
                movements.add(move)
        except ValueError:
            raise _invalid() from None
        replica, selected = self._record_sync_scope(serial, origin, store)
        if not self._historical_cashier_ready(selected):
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        key = f'{selected.code}:return:{return_id}'
        journal = self.sudo().with_context(_sales_receiver=_RECEIVING)
        snapshot = dict(payload, schema=RETURN_RECEIPT_SCHEMA)
        fingerprint = sha256(json.dumps(snapshot, sort_keys=True, allow_nan=False).encode()).hexdigest()
        result = dict(state='received', kind='return', db_serial=serial, res_id=return_id)
        prior = journal.search([('replica_id', '=', replica.id), ('source_reference', '=', key)], limit=1)
        if prior:
            if prior.payload_hash != fingerprint or prior.result != result:
                raise _invalid()
            return prior.result
        original = self._record_sync_document(replica, selected, 'sale', original_id)
        if original and original.receipt_id.snapshot.get('schema') not in (SCHEMA, REVIEW_SCHEMA):
            raise _invalid()
        refs = {line: self._historical_line_reference(selected, line) for line in proofs}
        if refs and (
                journal.search_count([('replica_id', '=', replica.id),
                                      ('source_reference', 'in', list(refs.values()))], limit=1)
                or self.env['ab_sales_return_line'].sudo().search_count(
                    [('db_serial', '=', serial), ('res_id', 'in', list(proofs))], limit=1)):
            raise _invalid()
        sources = {source.id: source for source, in self.env['ab_inventory'].sudo()._read_group([
            ('store_id', '=', selected.id), ('status', '=', 'saved'),
            ('source_id', 'in', list({row['source'] for row, _, _ in proofs.values()})),
        ], ['source_id'])} if proofs else {}
        for row, product, reference_qty in proofs.values():
            source = sources.get(row['source'])
            if not source or source.product_id.code != product:
                raise _invalid()
            rate = _number(source.basis_box_factor, True) / _number(source.basis_physical_per_box, True)
            if abs(stock_piece_quantity(row['qty']) * rate - reference_qty) > Decimal('0.000001'):
                raise _invalid()
        receipt = journal.create({
            'replica_id': replica.id, 'source_reference': key, 'payload_hash': fingerprint,
            'request_id': str(uuid5(NAMESPACE_URL, f'ab-record-sync/{serial}/{key}')),
            'snapshot': snapshot, 'result': result,
        })
        if refs:
            journal.create([{
                'replica_id': replica.id, 'source_reference': refs[line], 'payload_hash': fingerprint,
                'request_id': str(uuid5(NAMESPACE_URL, f'ab-record-sync/{serial}/{refs[line]}')),
                'snapshot': {'schema': RETURN_RECEIPT_SCHEMA, 'receipt': receipt.id, 'return_id': return_id, 'row': row},
            } for line, (row, _, _) in proofs.items()])
        return result

    @api.model
    def _sync_historical_inventory(self, serial, origin, db_serial, store, rows, proofs, json_metadata):
        if type(db_serial) is not int or db_serial != serial:
            raise _invalid()
        replica, selected = self._record_sync_scope(serial, origin, store)
        historical, native = [], []
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or type(row.get('res_id')) is not int or row['res_id'] in seen:
                raise _invalid()
            seen.add(row['res_id'])
            proof = proofs.get(row.get('line')) if row.get('model_ref') == 'ab_sales_return_line' else None
            if not proof:
                native.append(row)
                continue
            if (row != proof.snapshot['row'] or proof.replica_id != replica
                    or type(row['source']) is not int or type(row['qty']) not in (int, float)):
                raise _invalid()
            historical.append((row, proof.snapshot['return_id'], proof.snapshot['receipt']))
        if native:
            result = self.sync_branch_inventory(serial, origin, db_serial, store, native, json_metadata=json_metadata)
            if result['state'] != 'received':
                return result
        header_model = self.env['ab_inventory_header'].sudo()
        references = {return_id: f'branch-return/historical/{serial}/{return_id}' for _, return_id, _ in historical}
        receipt_ids = {return_id: receipt for _, return_id, receipt in historical}
        headers = {header.header_ref: header for header in header_model.search([
            ('store_id', '=', selected.id), ('header_ref', 'in', list(references.values())),
        ])}
        for return_id, ref in references.items():
            if ref not in headers:
                headers[ref] = header_model.create(dict(store_id=selected.id, header_ref=ref,
                                                        model_ref='ab_sales_sync_request', res_id=receipt_ids[return_id]))
        vals = [dict(res_id=row['res_id'], model_ref=row['model_ref'], qty=row['qty'], store_id=selected.id,
                     source_id=row['source'], header_id=headers[references[return_id]].id,
                     header_ref=references[return_id]) for row, return_id, _ in historical]
        moves = self.env['ab_inventory'].sudo()._mirror_branch_movements(serial, vals)
        expected = {val['res_id']: val['header_id'] for val in vals}
        if any(move.header_id != expected[move.res_id] for move in moves):
            raise _invalid()
        return dict(state='received', db_serial=serial, res_ids=sorted(seen))

    @api.model
    def _historical_import_replica(self, serial, origin):
        if not self.env.su:
            raise ValueError('Historical import must run in the administrative Odoo shell')
        replica = self.env['ab_replica_db'].search(
            fields.Domain('db_serial', '=', record_id(serial))
            & fields.Domain('active', '=', True) & fields.Domain('receive_branch_sales', '=', True), limit=2,
        )
        if (len(replica) != 1 or not replica.sales_api_user_id
                or not replica.sales_origin or _sales_origin(origin) != replica.sales_origin):
            raise ValueError('The Branch identity does not match the Central stock binding')
        return replica

    @api.model
    def _historical_import_compare(self, sale, store, bill, occurred, amount, lines):
        if sale.store_id != store or sale.status != 'saved':
            raise ValueError('Existing bill is assigned to another store or is not Paid')
        if (sale.occurred_at != occurred or decimal_number(sale.amount, step=MONEY) != amount
                or len(sale.line_ids) != len(lines)):
            raise ValueError('Existing Paid bill does not match the source date, total, or line count')
        original_serial = (sale.json_metadata or {}).get('external_serial')
        if original_serial is not None and original_serial != bill['external_serial']:
            raise ValueError('Existing bill has a different external receipt number')
        for line in sale.line_ids:
            metadata = line.json_metadata or {}
            received = (
                line.product_code, line.unit,
                decimal_number(line.qty, positive=True), decimal_number(line.factor, positive=True),
                decimal_number(line.sell_price), decimal_number(metadata.get('net_amount')),
            )
            if received != lines.get(line.res_id):
                raise ValueError('Existing bill has missing or mismatched original lines')

    @api.model
    def _historical_import_bill(self, replica, stores, bill, *, apply):
        fields_required = {'id', 'store', 'external_serial', 'occurred_at', 'amount', 'delivery', 'lines'}
        if not isinstance(bill, dict) or bill.keys() not in (fields_required, fields_required | {'review'}):
            raise ValueError('Invalid historical bill')
        source_id = record_id(bill['id'])
        if bill['external_serial'] is not False:
            record_id(bill['external_serial'])
        if type(bill['delivery']) is not bool:
            raise ValueError('Invalid delivery flag')
        if not isinstance(bill['occurred_at'], str):
            raise ValueError('Invalid source bill date')
        occurred = fields.Datetime.to_datetime(bill['occurred_at'])
        if not occurred or occurred > fields.Datetime.now():
            raise ValueError('Invalid source bill date')
        store = stores.get(text(bill['store'], 64))
        if not store:
            raise ValueError('Store is not allowed for this Branch')
        self._check_exclusive_stock_replica(store, replica)
        if apply:
            store.lock_for_update()
        Sales = self.env['ab_sales_header'].with_context(_sales_receiver=_RECEIVING)
        sale = Sales.search(fields.Domain('db_serial', '=', replica.db_serial)
                            & fields.Domain('res_id', '=', source_id), limit=1)
        review = review_evidence(bill['review']) if 'review' in bill else False
        if sale and (review or sale.receipt_id.snapshot.get('schema') == REVIEW_SCHEMA):
            if sale.store_id != store:
                raise ValueError('Existing bill is assigned to another store')
            return 'skipped', []
        lines = valid_lines(bill['lines'], review=bool(review))
        if review:
            if bill['amount'] is not False or any(line[5] is not None for line in lines.values()):
                raise ValueError('A bill needing review cannot specify a verified paid amount')
            amount = Decimal(0)  # Required storage placeholder; not a paid total.
        else:
            amount = decimal_number(bill['amount'], step=MONEY)
            if sum(line[5] for line in lines.values()) != amount:
                raise ValueError('Verified line amounts do not add up to the paid bill total')
        codes = sorted({line[0] for line in lines.values()})
        for start in range(0, len(codes), 200):
            self._validate_codes(codes[start:start + 200])
        if sale:
            self._historical_import_compare(sale, store, bill, occurred, amount, lines)
            return 'skipped', []
        key = f'{store.code}:sale:{source_id}'
        journal = self.with_context(_sales_receiver=_RECEIVING)
        if journal.search_count(fields.Domain('replica_id', '=', replica.id)
                                & fields.Domain('source_reference', '=', key), limit=1):
            raise ValueError('Existing receipt identity has no matching bill; reconcile it before importing')
        issues = review['issues'] if review else []
        if not apply:
            return ('review_ready' if review else 'ready'), issues
        snapshot = dict(bill, schema=REVIEW_SCHEMA if review else SCHEMA)
        if review:
            # Explicitly not a native payment, sale, or stock operation.
            snapshot['kind'] = 'historical_review'
        fingerprint = sha256(json.dumps(snapshot, sort_keys=True, allow_nan=False).encode()).hexdigest()
        receipt = journal.create({
            'replica_id': replica.id, 'source_reference': key, 'payload_hash': fingerprint, 'snapshot': snapshot,
            'request_id': str(uuid5(NAMESPACE_URL, f'ab-record-sync/{replica.db_serial}/{key}')),
            'result': {'state': 'needs_review' if review else 'historical_import', 'res_id': source_id},
        })
        Sales.create({
            'receipt_id': receipt.id, 'replica_id': replica.id, 'store_id': store.id,
            'occurred_at': occurred, 'res_id': source_id, 'amount': float(amount),
            'status': 'pending' if review else 'saved', 'json_message': review,
            'json_metadata': {'historical': True, 'external_serial': bill['external_serial'],
                              'is_delivery': bill['delivery']},
            'line_ids': [fields.Command.create({
                'res_id': identity, 'product_code': product, 'unit': unit,
                'qty': float(qty), 'factor': float(factor), 'sell_price': float(price),
                'json_metadata': {'net_amount': float(net)} if net is not None else False,
            }) for identity, (product, unit, qty, factor, price, net) in lines.items()],
        })
        return ('review_imported' if review else 'imported'), issues

    @api.model
    def _import_historical_bills(self, serial, origin, bills, *, apply=False):
        replica = self._historical_import_replica(serial, origin)
        if (type(apply) is not bool or not isinstance(bills, list) or len(bills) > 500
                or any(not isinstance(bill, dict) for bill in bills)):
            raise ValueError('Invalid import batch')
        companies = replica.sales_api_user_id.company_ids
        candidates = replica.allowed_sales_store_ids.filtered(
            lambda store: store.active and store.allow_sale and store.sales_company_id in companies,
        )
        stores = {store.code: store for store in candidates if store.code}
        if len(stores) != len(candidates):
            raise ValueError('Central store codes are missing or ambiguous')
        result = {'imported': 0, 'skipped': 0, 'ready': 0, 'review_ready': 0, 'review_imported': 0,
                  'reviews': [], 'errors': []}
        for bill in sorted(bills, key=lambda row: (str(row.get('store')), str(row.get('id')))):
            try:
                with self.env.cr.savepoint(flush=apply):
                    state, issues = self._historical_import_bill(replica, stores, bill, apply=apply)
            except (ValueError, AccessError, ValidationError) as exc:
                result['errors'].append([bill.get('id'), str(exc)])
            except IntegrityError:
                result['errors'].append([bill.get('id'), 'Conflicting original bill or line identity; nothing overwritten'])
            else:
                result[state] += 1
                if issues:
                    result['reviews'].append([bill['id'], issues])
        return result

    @api.model
    def _historical_cashier_ready(self, store):
        if ('ab_sales_cashier_header' not in self.env
                or not self.env.user.has_group('ab_sales_cashier.group_handover_transport')):
            return False
        account = self.env['ab_sales_cashier_account'].sudo()
        return bool(account.search_count(
            account._store_domain(store) & fields.Domain('account_type', 'in', ['cash', 'wallet']),
            limit=1,
        ))

    @api.model
    @api.readonly
    def historical_return_reference(self, serial, origin, store, sale_id):
        replica, stores = self._scope(serial, origin, write=True)
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        self._check_exclusive_stock_replica(selected, replica)
        sale = self._record_sync_document(replica, selected, 'sale', record_id(sale_id))
        if not sale or sale.status != 'saved' or needs_historical_review(sale):
            return {'state': 'missing'}
        if not self._historical_cashier_ready(selected):
            return {'state': 'cashier_unavailable'}
        lines = []
        for line in sale.line_ids:
            net = (line.json_metadata or {}).get('net_amount')
            if net is None:
                return {'state': 'missing'}
            lines.append(dict(id=line.res_id, product=line.product_code, unit=line.unit, qty=line.qty,
                              factor=line.factor, price=line.sell_price, net=net))
        return dict(state='paid', sale_id=sale_id, store=store,
                    occurred_at=fields.Datetime.to_string(sale.occurred_at), amount=sale.amount, lines=lines)

    @api.model
    def _historical_stock_reference(self, store, return_id):
        return f'{store.code}:historical-return-stock:{return_id}'

    @api.model
    def historical_return_stock_ack(self, serial, origin, store, return_id, rows):
        """Authorize the exact restock lines before Branch makes its stock sellable."""
        replica, selected = self._record_sync_scope(serial, origin, store)
        return_id = record_id(return_id)
        if not self._historical_cashier_ready(selected):
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        header = self._record_sync_document(replica, selected, 'return', return_id)
        if (not header or header.sale_id.status != 'saved' or needs_historical_review(header.sale_id)
                or header.receipt_id.snapshot.get('schema') != 'branch-record-1'
                or not isinstance(rows, list) or not 0 < len(rows) <= 250):
            raise ValidationError(self.env._('Invalid sales stock request.'))
        expected = {line.res_id: line for line in header.line_ids}
        accepted = {}
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'line', 'source', 'qty'}:
                raise ValidationError(self.env._('Invalid sales stock request.'))
            line_id, batch_id = record_id(row['line']), record_id(row['source'])
            qty = stock_piece_quantity(row['qty'])
            if line_id not in expected or line_id in accepted or qty <= 0:
                raise ValidationError(self.env._('Invalid sales stock request.'))
            accepted[line_id] = dict(line=line_id, source=batch_id, qty=stock_piece_payload(qty))
        if set(expected) != set(accepted):
            raise ValidationError(self.env._('Invalid sales stock request.'))
        rows = [accepted[key] for key in sorted(accepted)]
        key = self._historical_stock_reference(selected, return_id)
        journal = self.sudo().with_context(_sales_receiver=_RECEIVING)
        payload = dict(return_id=return_id, rows=rows)
        fingerprint = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        reference = dict(state='confirmed', store=store, return_id=return_id)
        prior = journal.search(fields.Domain('replica_id', '=', replica.id)
                               & fields.Domain('source_reference', '=', key), limit=1)
        if prior:
            if prior.payload_hash != fingerprint or prior.result != reference:
                raise ValidationError(self.env._('Invalid sales stock request.'))
            return prior.result
        source_ids = {row['source'] for row in rows}
        released = {source.id: source for source, in self.env['ab_inventory'].sudo()._read_group(
            fields.Domain('store_id', '=', selected.id) & fields.Domain('source_id', 'in', list(source_ids))
            & fields.Domain('status', '=', 'saved') & fields.Domain('qty', '>', 0), ['source_id'])}
        today = fields.Date.context_today(self)
        for row in rows:
            line = expected[row['line']]
            source = released.get(row['source'])
            if not source or source.product_id.code != line.product_code or (source.exp_date and source.exp_date < today):
                raise ValidationError(self.env._('Invalid sales stock request.'))
            rate = (decimal_number(source.basis_box_factor, positive=True)
                    / decimal_number(source.basis_physical_per_box, positive=True))
            if abs(decimal_number(row['qty'], positive=True) * rate
                   - decimal_number(line.qty, positive=True) * decimal_number(line.factor, positive=True)) > Decimal('0.000001'):
                raise ValidationError(self.env._('Invalid sales stock request.'))
        journal.create({
            'replica_id': replica.id, 'source_reference': key,
            'request_id': str(uuid5(NAMESPACE_URL, f'ab-historical-return/{replica.db_serial}/{key}')),
            'payload_hash': fingerprint, 'snapshot': payload, 'result': reference,
        })
        return reference

    @api.model
    def sync_branch_inventory(self, serial, origin, db_serial, store, rows, json_metadata=None):
        # Existing native deliveries keep their protocol. Historical stock
        # must match the standalone authorization exactly before that protocol posts it.
        if isinstance(rows, list) and len(rows) <= 100:
            return_rows = [row for row in rows if isinstance(row, dict)
                           and row.get('model_ref') == 'ab_sales_return_line']
            if return_rows:
                replica, stores = self._scope(serial, origin, write=True)
                selected = stores.filtered(lambda candidate: candidate.code == store)
                if len(selected) != 1:
                    raise AccessError(self.env._('Branch sales stock access is unavailable.'))
                line_ids = [record_id(row.get('line')) for row in return_rows]
                refs = {self._historical_line_reference(selected, line): line for line in line_ids}
                proofs = {refs[receipt.source_reference]: receipt for receipt in self.sudo().search([
                    ('replica_id', '=', replica.id), ('source_reference', 'in', list(refs)),
                ]) if receipt.snapshot.get('schema') == RETURN_RECEIPT_SCHEMA}
                if proofs:
                    return self._sync_historical_inventory(serial, origin, db_serial, store, rows, proofs, json_metadata)
                lines = self.env['ab_sales_return_line'].sudo().search(
                    fields.Domain('db_serial', '=', replica.db_serial)
                    & fields.Domain('header_id.replica_id', '=', replica.id)
                    & fields.Domain('header_id.store_id', '=', selected.id)
                    & fields.Domain('res_id', 'in', line_ids),
                )
                headers = {line.header_id.res_id: line.header_id for line in lines}
                acknowledgments = {record.source_reference: record for record in self.sudo().search(
                    fields.Domain('replica_id', '=', replica.id)
                    & fields.Domain('source_reference', 'in', [self._historical_stock_reference(selected, key)
                                                                for key in headers]),
                )}
                authorized = {}
                for key, header in headers.items():
                    proof = acknowledgments.get(self._historical_stock_reference(selected, key))
                    if proof:
                        authorized.update({value['line']: value for value in proof.snapshot['rows']})
                    elif header.sale_id.receipt_id.snapshot.get('schema') in (SCHEMA, REVIEW_SCHEMA):
                        raise ValidationError(self.env._('Invalid sales stock request.'))
                for row in return_rows:
                    approved = authorized.get(row['line'])
                    if approved and approved != {key: row.get(key) for key in ('line', 'source', 'qty')}:
                        raise ValidationError(self.env._('Invalid sales stock request.'))
        return super().sync_branch_inventory(serial, origin, db_serial, store, rows, json_metadata=json_metadata)
